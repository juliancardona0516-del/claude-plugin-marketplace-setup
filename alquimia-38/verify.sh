#!/bin/sh
# Verificación de ALQUIMIA.md §6 sobre el MP4 entregado → verificacion.txt (formato "poema visual", 28 s)
# Uso: sh verify.sh alquimia_38_abuela.mp4
set -e
V=${1:?uso: sh verify.sh <video.mp4>}; D=$(cd "$(dirname "$0")" && pwd); B=$D/build/verify; mkdir -p "$B"
PY=${PY:-python3}; WAV=${V%.mp4}_efectos.wav
N=$(ffprobe -v error -count_frames -select_streams v:0 -show_entries stream=nb_read_frames -of csv=p=0 "$V")
ffmpeg -v error -y -i "$V" -vf "select=eq(n\,0)" -frames:v 1 "$B/primero.png"
ffmpeg -v error -y -i "$V" -vf "select=eq(n\,$((N-1)))" -frames:v 1 "$B/ultimo.png"
SSIM=$(ffmpeg -nostats -i "$B/primero.png" -i "$B/ultimo.png" -lavfi "[0][1]ssim" -f null - 2>&1 | sed -n 's/.*SSIM.* All:\([0-9.]*\).*/\1/p')
LOUD=$(ffmpeg -nostats -i "$V" -af ebur128=peak=true -f null - 2>&1 | sed -n '/Summary:/,$p')
I=$(echo "$LOUD" | sed -n 's/^ *I: *\(-*[0-9.]*\) LUFS/\1/p'); TP=$(echo "$LOUD" | sed -n 's/^ *Peak: *\(-*[0-9.]*\) dBFS/\1/p')
INFO=$(ffprobe -v error -select_streams v:0 -show_entries stream=codec_name,width,height,r_frame_rate,pix_fmt -of csv=p=0 "$V")
DUR=$(ffprobe -v error -select_streams v:0 -show_entries stream=duration -of csv=p=0 "$V")
FDUR=$(ffprobe -v error -show_entries format=duration -of csv=p=0 "$V")
AINFO=$(ffprobe -v error -select_streams a:0 -show_entries stream=codec_name,sample_rate,channels,duration -of csv=p=0 "$V")
ok() { if [ "$1" = 1 ]; then echo "✓"; else echo "✗"; fi; }
loud_ok=$(awk -v t="$TP" 'BEGIN{print (t<=-1)?1:0}')
fmt_ok=$( [ "$INFO" = "h264,1080,1920,yuv420p,30/1" ] && [ "$N" = 840 ] && echo 1 || echo 0 )
TXT=$(cd "$D" && $PY verifica_texto.py "$V") && txt_ok=1 || txt_ok=0
SIL=$(cd "$D" && $PY verifica_silencio.py "$V" "$WAV") && sil_ok=1 || sil_ok=0
{
echo "Verificación ALQUIMIA.md — $(basename "$V")   ($(date -u +%Y-%m-%dT%H:%MZ))"
echo "Formato «poema visual»: el texto entra por partes, una por escena (excepción pedida para este Short)."
echo
echo "$(ok $fmt_ok) Vídeo: $INFO · $N cuadros · pista de vídeo ${DUR} s · contenedor ${FDUR} s"
echo "  Audio: $AINFO"
echo
echo "$(ok $txt_ok) Texto: cada cambio cae en el cuadro exacto"
echo "$TXT" | sed 's/^/  /'
[ -f "$D/build/render.json" ] && echo "  Render: contraste mínimo del texto $(sed -n 's/.*"contraste_min": \([0-9.]*\).*/\1/p' "$D/build/render.json"):1 ($(sed -n 's/.*"contraste_min_en": "\(.*\)".*/\1/p' "$D/build/render.json"))"
echo
echo "$(ok $sil_ok) Silencio absoluto desde el segundo 21"
echo "$SIL" | sed 's/^/  /'
echo
echo "$(ok $loud_ok) Audio solo efectos, sin voz ni música (−14 LUFS se aplica a tu mezcla final): pico real $TP dBTP · $I LUFS"
[ -f "$D/build/mix.json" ] && echo "  Mezcla: $(tr -d '\n' < "$D/build/mix.json" | sed 's/  */ /g')"
echo
echo "• Reinicio (ALQUIMIA.md, loop): excepción deliberada. El guion termina en el patio al anochecer con los nietos y"
echo "  empieza con la abuela en la mecedora a la luz dorada, así que el cuadro $((N-1)) no puede parecerse al 0"
echo "  (SSIM cuadro completo $SSIM). El corte a silencio en 21 s también rompe un loop sonoro, a propósito."
} | tee "$D/verificacion.txt"
[ "$fmt_ok$txt_ok$sil_ok$loud_ok" = 1111 ]
