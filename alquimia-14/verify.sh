#!/bin/sh
# Verificación de ALQUIMIA.md §6 sobre el MP4 entregado → verificacion.txt
# Uso: sh verify.sh alquimia_01.mp4
set -e
V=${1:?uso: sh verify.sh <video.mp4>}; D=$(dirname "$0"); B=$D/build/verify; mkdir -p "$B"
N=$(ffprobe -v error -count_frames -select_streams v:0 -show_entries stream=nb_read_frames -of csv=p=0 "$V")
ffmpeg -v error -y -i "$V" -vf "select=eq(n\,0)" -frames:v 1 "$B/primero.png"
ffmpeg -v error -y -i "$V" -vf "select=eq(n\,$((N-1)))" -frames:v 1 "$B/ultimo.png"
CMP=$(ffmpeg -nostats -i "$B/primero.png" -i "$B/ultimo.png" -lavfi "[0][1]ssim;[0][1]psnr" -f null - 2>&1 | grep -E "SSIM|PSNR")
SSIM=$(echo "$CMP" | sed -n 's/.*SSIM.* All:\([0-9.]*\).*/\1/p')
PSNR=$(echo "$CMP" | sed -n 's/.*PSNR.* average:\([0-9.a-z]*\).*/\1/p')
MD5A=$(ffmpeg -v error -i "$B/primero.png" -f md5 -); MD5B=$(ffmpeg -v error -i "$B/ultimo.png" -f md5 -)
LOUD=$(ffmpeg -nostats -i "$V" -af ebur128=peak=true -f null - 2>&1 | sed -n '/Summary:/,$p')
I=$(echo "$LOUD" | sed -n 's/^ *I: *\(-*[0-9.]*\) LUFS/\1/p'); TP=$(echo "$LOUD" | sed -n 's/^ *Peak: *\(-*[0-9.]*\) dBFS/\1/p')
INFO=$(ffprobe -v error -select_streams v:0 -show_entries stream=codec_name,width,height,r_frame_rate,pix_fmt -of csv=p=0 "$V")
DUR=$(ffprobe -v error -select_streams v:0 -show_entries stream=duration -of csv=p=0 "$V")
AINFO=$(ffprobe -v error -select_streams a:0 -show_entries stream=codec_name,sample_rate,channels,duration -of csv=p=0 "$V")
ok() { if [ "$1" = 1 ]; then echo "✓"; else echo "✗"; fi; }
loop_ok=$(awk -v s="$SSIM" -v p="$PSNR" 'BEGIN{print (s>=0.99 && (p=="inf" || p>=45))?1:0}')
# con voz: −14 LUFS ±0,5 y pico ≤ −1 dBTP · sin voz (solo efectos; la música la añade el autor): solo pico ≤ −1 dBTP
if grep -q '"voz": null' "$D/build/mix.json" 2>/dev/null; then CON_VOZ=0; else CON_VOZ=1; fi
loud_ok=$(awk -v i="$I" -v t="$TP" -v v="$CON_VOZ" 'BEGIN{print ((v==0 || (i>=-14.5 && i<=-13.5)) && t<=-1)?1:0}')
fmt_ok=$( [ "$INFO" = "h264,1080,1920,yuv420p,30/1" ] && echo 1 || echo 0 )
{
echo "Verificación ALQUIMIA.md — $(basename "$V")   ($(date -u +%Y-%m-%dT%H:%MZ))"
echo
echo "$(ok $fmt_ok) Vídeo: $INFO · $N cuadros · ${DUR} s"
echo "  Audio: $AINFO"
echo "$(ok $loop_ok) Loop (cuadro 0 vs cuadro $((N-1)) del MP4): SSIM $SSIM · PSNR $PSNR dB"
if [ "$MD5A" = "$MD5B" ]; then echo "  MD5 de los dos cuadros decodificados: idénticos ($MD5A)"; else echo "  MD5 decodificados: $MD5A / $MD5B"; fi
[ -f "$D/build/render.json" ] && echo "  Render (antes de codificar): $(tr -d '\n' < "$D/build/render.json" | sed 's/  */ /g')"
if [ "$CON_VOZ" = 1 ]; then echo "$(ok $loud_ok) Sonoridad (mezcla con voz): $I LUFS integrados · pico real $TP dBTP"
else echo "$(ok $loud_ok) Audio solo efectos, sin música (−14 LUFS se aplica a tu mezcla final): pico real $TP dBTP · $I LUFS"; fi
[ -f "$D/build/mix.json" ] && echo "  Mezcla: $(tr -d '\n' < "$D/build/mix.json" | sed 's/  */ /g')"
} | tee "$D/verificacion.txt"
[ "$loop_ok$loud_ok$fmt_ok" = 111 ]
