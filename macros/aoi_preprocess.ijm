// Pre-processing deterministico AOI PCB v2 (headless -batch)
// Riceve la PCB gia' rettificata, ritagliata (zero sfondo nero) e normalizzata in scala 1:1.
// Argomenti separati da ';': "input_img;output_mask;polarity"
setBatchMode(true);

args = split(getArgument(), ";");
inputPath  = args[0];
outputMask = args[1];
polarity   = args[2]; // "dark_tracks" o "light_tracks"

open(inputPath);
run("8-bit");

// Normalizzazione contrasto (mantiene intatti spur e open sottili)
run("Enhance Contrast...", "saturated=0.5");
run("Apply LUT");

// Binarizzazione Otsu pura su sola area PCB (piste = 0 NERO, substrato = 255 BIANCO)
setOption("BlackBackground", true);
if (polarity == "light_tracks") {
    setAutoThreshold("Otsu");
} else {
    setAutoThreshold("Otsu dark");
}
run("Convert to Mask");

saveAs("PNG", outputMask);
close("*");
