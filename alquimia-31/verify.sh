#!/bin/sh
# Verificación de ALQUIMIA.md §6 sobre el MP4 entregado → verificacion.txt (formato "poema visual", 20 s)
# Uso: sh verify.sh alquimia_31_poema.mp4
set -e
V=${1:?uso: sh verify.sh <video.mp4>}; D=$(cd "$(dirname "$0")" && pwd); B=$D/build/verify; mkdir -p "$B"
PY=${PY:-python3}
N=$(ffprobe -v error -count_frames -select_streams v:0 -show_entries stream=nb_read_frames -of csv=p=0 "$V")
ffmpeg -v error -y -i "$V" -vf "select=eq(n\,0)" -frames:v 1 "$B/primero.png"
ffmpeg -v error -y -i "$V" -vf "select=eq(n\,$((N-1)))" -frames:v 1 "$B/ultimo.png"
cmp_ssim() { ffmpeg -nostats -i "$1" -i "$2" -lavfi "$3" -f null - 2>&1 | sed -n 's/.*SSIM.* All:\([0-9.]*\).*/\1/p'; }
SSIM=$(cmp_ssim "$B/primero.png" "$B/ultimo.png" "[0][1]ssim")
SSIM_K=$(cmp_ssim "$B/primero.png" "$B/ultimo.png" "[0]crop=300:520:0:1360[a];[1]crop=300:520:0:1360[b];[a][b]ssim")
SSIM_S=$(cmp_ssim "$B/primero.png" "$B/ultimo.png" "[0]crop=1080:300:0:620[a];[1]crop=1080:300:0:620[b];[a][b]ssim")
LOUD=$(ffmpeg -nostats -i "$V" -af ebur128=peak=true -f null - 2>&1 | sed -n '/Summary:/,$p')
I=$(echo "$LOUD" | sed -n 's/^ *I: *\(-*[0-9.]*\) LUFS/\1/p'); TP=$(echo "$LOUD" | sed -n 's/^ *Peak: *\(-*[0-9.]*\) dBFS/\1/p')
INFO=$(ffprobe -v error -select_streams v:0 -show_entries stream=codec_name,width,height,r_frame_rate,pix_fmt -of csv=p=0 "$V")
DUR=$(ffprobe -v error -select_streams v:0 -show_entries stream=duration -of csv=p=0 "$V")
AINFO=$(ffprobe -v error -select_streams a:0 -show_entries stream=codec_name,sample_rate,channels,duration -of csv=p=0 "$V")
ok() { if [ "$1" = 1 ]; then echo "✓"; else echo "✗"; fi; }
loud_ok=$(awk -v t="$TP" 'BEGIN{print (t<=-1)?1:0}')
fmt_ok=$( [ "$INFO" = "h264,1080,1920,yuv420p,30/1" ] && [ "$N" = 600 ] && echo 1 || echo 0 )
loop_ok=$(awk -v k="$SSIM_K" -v s="$SSIM_S" 'BEGIN{print (k>=0.97 && s>=0.97)?1:0}')
TXT=$(cd "$D" && $PY verifica_texto.py "$V") && txt_ok=1 || txt_ok=0
{
echo "Verificación ALQUIMIA.md — $(basename "$V")   ($(date -u +%Y-%m-%dT%H:%MZ))"
echo "Formato «poema visual»: la frase entra por partes, una por escena (excepción pedida para este Short)."
echo
echo "$(ok $fmt_ok) Vídeo: $INFO · $N cuadros · ${DUR} s"
echo "  Audio: $AINFO"
echo
echo "$(ok $txt_ok) Texto: cada cambio cae en el segundo exacto"
echo "$TXT" | sed 's/^/  /'
echo
echo "$(ok $loop_ok) Reinicio natural (cuadro $((N-1)) → cuadro 0). El pedido termina en el nido vacío y empieza con las águilas"
echo "  y la frase entrando, así que los dos cuadros no pueden ser idénticos. El plano final es la misma placa, con la"
echo "  misma cámara, la misma luz y Kitsu en la misma pose:"
echo "  SSIM rama + Kitsu + roca: $SSIM_K · SSIM franja del horizonte: $SSIM_S · SSIM cuadro completo: $SSIM"
[ -f "$D/build/render.json" ] && echo "  Render: contraste mínimo del texto $(sed -n 's/.*"contraste_min": \([0-9.]*\).*/\1/p' "$D/build/render.json"):1 ($(sed -n 's/.*"contraste_min_en": "\(.*\)".*/\1/p' "$D/build/render.json"))"
echo
echo "$(ok $loud_ok) Audio solo efectos, sin voz ni música (−14 LUFS se aplica a tu mezcla final): pico real $TP dBTP · $I LUFS"
[ -f "$D/build/mix.json" ] && echo "  Mezcla: $(tr -d '\n' < "$D/build/mix.json" | sed 's/  */ /g')"
} | tee "$D/verificacion.txt"
[ "$fmt_ok$txt_ok$loop_ok$loud_ok" = 1111 ]
