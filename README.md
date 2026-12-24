# TemizBilgi

> A small desktop app that strips personal metadata (GPS, device, dates, author, software) from videos without re-encoding. FFmpeg + ExifTool, Turkish interface.

Telefonla çekilen videonun içinde konum, cihaz modeli, çekim tarihi ve düzenleme programının adı saklı olabilir. Videoyu birine gönderdiğinizde bunlar da gidebilir. TemizBilgi önce hangi izlerin olduğunu gösterir, sonra siler.

![TemizBilgi penceresi: solda bırakma alanı, sağda dosya, altta videodaki kişisel ve teknik bilgiler](ekran.png)

- Görüntü ve ses yeniden kodlanmaz, kalite aynı kalır.
- Yeni dosya `video_clean.mp4` adıyla yazılır, aslına dokunulmaz. İsterseniz üzerine yazdırabilirsiniz.
- Klasör bırakırsanız içindeki bütün videoları alır.
- Altyazı, veri kanalı ve gömülü kapak resmi yeni dosyaya alınmaz. Bazı drone'lar uçuş konumunu altyazıya yazıyor.
- Çözünürlük, süre, codec gibi oynatma bilgileri kalır.
- İş bitince dosya yeniden okunur ve kalan kişisel iz sayısı gösterilir.

## Kurulum

Windows, Python 3.10+, [FFmpeg](https://ffmpeg.org) ve [ExifTool](https://exiftool.org) gerekir.

```bash
pip install -r requirements.txt
python app.py
```

`baslat.bat` da aynı işi yapar. FFmpeg ve ExifTool'u kurmak istemezseniz `ffmpeg.exe`, `ffprobe.exe` ve `exiftool.exe` dosyalarını `tools` klasörüne koyun.

## Bilmeniz gerekenler

Program yalnız dosyanın içindeki bilgiyi siler. Görüntüdeki tabelayı, plakayı ya da sesi değiştirmez. Dosya adına da dokunmaz.

MIT lisansı.
