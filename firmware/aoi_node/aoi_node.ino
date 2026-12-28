#include <TinyMLShield.h>

#ifndef OV7670_VSYNC
#define OV7670_VSYNC 8
#endif
#ifndef OV7670_HREF
#define OV7670_HREF A1
#endif
#ifndef OV7670_PLK
#define OV7670_PLK A0
#endif

// Imposta a 1 quando colleghi i LED esterni della stazione AOI (Grove D12 / A7)
#define ENABLE_EXT_LEDS 0
constexpr int PIN_LED_PASS = 12;
constexpr int PIN_LED_FAIL = A7;

// Acquisizione full-sensor dal VGA 640x480 YUV422 in streaming sul bus DVP:
//   - CAP: 320x240 Grayscale (subsampling 2x2 -> 76.800 byte, zero crop, 4x pixel rispetto a V1)
//   - PRV: 160x120 Grayscale (subsampling 4x4 -> 19.200 byte, per live_view.py)
constexpr int VGA_W = 640;
constexpr int VGA_H = 480;
constexpr int CAP_W = 320;
constexpr int CAP_H = 240;
constexpr int PRV_W = 160;
constexpr int PRV_H = 120;

uint8_t frameBuffer[CAP_W * CAP_H]; // 76.8 KB su 256 KB SRAM
bool cameraReady = false;

static inline const volatile uint32_t* pinInReg(pin_size_t pin) {
  return (digitalPinToPinName(pin) < 32) ? &NRF_P0->IN : &NRF_P1->IN;
}

static inline uint32_t pinBitMask(pin_size_t pin) {
  return 1UL << (digitalPinToPinName(pin) % 32);
}

void setLedState(bool r, bool g, bool b) {
  // LED RGB integrato sulla Nano 33 BLE Sense: attivo-BASSO
  digitalWrite(LEDR, r ? LOW : HIGH);
  digitalWrite(LEDG, g ? LOW : HIGH);
  digitalWrite(LEDB, b ? LOW : HIGH);
#if ENABLE_EXT_LEDS
  digitalWrite(PIN_LED_PASS, (g && !r) ? HIGH : LOW);
  digitalWrite(PIN_LED_FAIL, (r && !g) ? HIGH : LOW);
#endif
}

// Lettura DVP in streaming: 640x480 YUV422 -> 320x240 Grayscale (1 riga/2, 1 pixel Y/2)
void readFrame320x240(uint8_t* dst) {
  const volatile uint32_t* vsyncPort = pinInReg(OV7670_VSYNC);
  const uint32_t vsyncMask = pinBitMask(OV7670_VSYNC);
  const volatile uint32_t* hrefPort = pinInReg(OV7670_HREF);
  const uint32_t hrefMask = pinBitMask(OV7670_HREF);
  const volatile uint32_t* pclkPort = pinInReg(OV7670_PLK);
  const uint32_t pclkMask = pinBitMask(OV7670_PLK);
  const volatile uint32_t* dataIn = &NRF_P1->IN;

  uint8_t* b = dst;
  constexpr int BYTES_PER_ROW = VGA_W * 2; // 1280 byte/riga (Y U Y V ...)

  noInterrupts();
  while ((*vsyncPort & vsyncMask) == 0);
  while ((*vsyncPort & vsyncMask) != 0);

  for (int i = 0; i < VGA_H; i++) {
    while ((*hrefPort & hrefMask) == 0);
    if ((i & 1) == 0) {
      for (int j = 0; j < BYTES_PER_ROW; j++) {
        while ((*pclkPort & pclkMask) != 0);
        if ((j & 3) == 0) { // j = 0, 4, 8, ... -> 1 luminanza Y ogni 2 pixel (320 px)
          uint32_t in = *dataIn;
          in >>= 2;
          in &= 0x3f03;
          in |= (in >> 6);
          *b++ = (uint8_t)in;
        }
        while ((*pclkPort & pclkMask) == 0);
      }
    }
    while ((*hrefPort & hrefMask) != 0);
  }
  interrupts();
}

// Lettura DVP veloce per anteprima live: 640x480 -> 160x120 Grayscale (1 riga/4, 1 pixel Y/4)
void readFrame160x120(uint8_t* dst) {
  const volatile uint32_t* vsyncPort = pinInReg(OV7670_VSYNC);
  const uint32_t vsyncMask = pinBitMask(OV7670_VSYNC);
  const volatile uint32_t* hrefPort = pinInReg(OV7670_HREF);
  const uint32_t hrefMask = pinBitMask(OV7670_HREF);
  const volatile uint32_t* pclkPort = pinInReg(OV7670_PLK);
  const uint32_t pclkMask = pinBitMask(OV7670_PLK);
  const volatile uint32_t* dataIn = &NRF_P1->IN;

  uint8_t* b = dst;
  constexpr int BYTES_PER_ROW = VGA_W * 2;

  noInterrupts();
  while ((*vsyncPort & vsyncMask) == 0);
  while ((*vsyncPort & vsyncMask) != 0);

  for (int i = 0; i < VGA_H; i++) {
    while ((*hrefPort & hrefMask) == 0);
    if ((i & 3) == 0) {
      for (int j = 0; j < BYTES_PER_ROW; j++) {
        while ((*pclkPort & pclkMask) != 0);
        if ((j & 7) == 0) {
          uint32_t in = *dataIn;
          in >>= 2;
          in &= 0x3f03;
          in |= (in >> 6);
          *b++ = (uint8_t)in;
        }
        while ((*pclkPort & pclkMask) == 0);
      }
    }
    while ((*hrefPort & hrefMask) != 0);
  }
  interrupts();
}

void sendFrame(int w, int h) {
  const int total = w * h;
  Serial.print("IMG_START,");
  Serial.print(w);
  Serial.print(",");
  Serial.println(h);

  constexpr int CHUNK = 512;
  for (int offset = 0; offset < total; offset += CHUNK) {
    int n = min(CHUNK, total - offset);
    Serial.write(frameBuffer + offset, n);
  }
  Serial.flush();
  Serial.println("IMG_END");
}

void setup() {
  pinMode(LEDR, OUTPUT);
  pinMode(LEDG, OUTPUT);
  pinMode(LEDB, OUTPUT);
#if ENABLE_EXT_LEDS
  pinMode(PIN_LED_PASS, OUTPUT);
  pinMode(PIN_LED_FAIL, OUTPUT);
#endif
  setLedState(false, false, false);

  Serial.begin(115200);
  delay(500);

  if (!Camera.begin(VGA, GRAYSCALE, 1, OV7675)) {
    cameraReady = false;
    setLedState(true, false, false); // ROSSO fisso = errore camera
    return;
  }

  cameraReady = true;
  readFrame160x120(frameBuffer);
  delay(100);
  readFrame160x120(frameBuffer);
  setLedState(false, false, true); // BLU fisso = pronto
}

void loop() {
  if (!Serial.available()) return;

  String cmd = Serial.readStringUntil('\n');
  cmd.trim();
  if (cmd.length() == 0) return;

  if (cmd == "PING") {
    if (cameraReady) {
      Serial.print("PONG,OV7675_V2,");
      Serial.print(CAP_W);
      Serial.print(",");
      Serial.println(CAP_H);
      setLedState(false, true, true);
      delay(100);
      setLedState(false, false, true);
    } else {
      Serial.println("PONG,CAM_ERR,0,0");
    }
    return;
  }

  if (cmd == "CAP") {
    if (!cameraReady) { Serial.println("ERR,CAM_NOT_READY"); return; }
    setLedState(true, true, false); // GIALLO = acquisizione 320x240
    readFrame320x240(frameBuffer);
    sendFrame(CAP_W, CAP_H);
    setLedState(false, false, true);
    return;
  }

  if (cmd == "PRV") {
    if (!cameraReady) { Serial.println("ERR,CAM_NOT_READY"); return; }
    readFrame160x120(frameBuffer);
    sendFrame(PRV_W, PRV_H);
    return;
  }

  if (cmd == "LED,PASS")  { setLedState(false, true, false); Serial.println("OK,LED_PASS");  return; }
  if (cmd == "LED,FAIL")  { setLedState(true, false, false); Serial.println("OK,LED_FAIL");  return; }
  if (cmd == "LED,READY") { setLedState(false, false, true); Serial.println("OK,LED_READY"); return; }

  Serial.print("ERR,UNKNOWN_CMD:");
  Serial.println(cmd);
}
