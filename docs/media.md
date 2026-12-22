# Lire une photo ou une note vocale

Les moteurs `rules` et `local` transcrivent le fichier sur la machine. Le texte obtenu suit ensuite le même parcours qu'une demande saisie au clavier. Le commerçant doit contrôler les montants, les dates et les quantités avant d'approuver. Le moteur `gemini` envoie le média à Google et utilise sa propre transcription. Pour rester hors ligne, choisir explicitement `rules` ou `local` et utiliser uniquement des exemples fictifs.

## Première utilisation locale

Après installation des dépendances Python, activer l'environnement du projet et lancer depuis la racine du dépôt.

```sh
cd backend
python -m app.media
cd ..
```

Cette commande télécharge environ 81 Mo, vérifie les empreintes SHA-256 et conserve les fichiers dans `backend/.models/`, exclu de Git. On peut la relancer pour réparer une installation incomplète. Le service ne télécharge aucun poids à la réception d'un fichier. Les tests ont été réalisés sous Windows x64 avec Python 3.13, sans exécutable Tesseract ni FFmpeg séparé.

## Photos

Limites de l'API — 8 Mo, 16 mégapixels, JPEG, PNG ou WebP. Pillow applique l'orientation de la photo et réduit sa plus grande dimension à 2 400 pixels si nécessaire. Tesseract lit les zones de texte séparées avec les modèles français et arabe. Une affiche nette avec une offre unique est plus facile à vérifier qu'un menu à plusieurs colonnes, où l'ordre de lecture peut associer un prix au mauvais produit.

Les [huit affiches synthétiques](../evaluation/images/) couvrent les prix en DT et millimes, les remises, les dates, les conditions absentes ou présentes et une promesse trompeuse. Elles ont été composées pour ce projet à partir des [textes de référence](../evaluation/images.json), sans photo externe. La commande `python evaluation/make_images.py` les reconstruit avec Arial, ou DejaVu Sans à défaut. Le dépôt ne contient aucune police.

Avec Tesseract 5.5.4, 7 transcriptions sur 8 correspondent exactement après retrait des lignes vides. Pour I07, « 10 % » devient « 10% ». Cela représente **1 caractère sur 449**, soit **0,22 %** d'erreur. Le moteur à règles conserve la remise correcte. On a choisi le mode texte épars sur ces mêmes affiches de développement. Les résultats ne prédisent donc pas la qualité sur des photos inédites, floues ou manuscrites. Voir [la méthode d'évaluation](evaluation.md).

## Notes vocales

La limite locale est de 60 secondes et 8 Mo. PyAV décode la première piste en mono à 16 kHz. Whisper Tiny multilingue traite le signal sur CPU en int8 et détecte automatiquement la langue. Il écarte les silences. Un premier appel peut prendre davantage de temps pendant le chargement du modèle.

Une phrase synthétique en anglais, générée avec la voix Windows Zira, a permis de vérifier le décodage et la transcription en WAV, WebM/Opus, OGG/Opus, MP4/AAC, MP3 et FLAC. Le modèle a conservé la quantité de deux pizzas et le prix de quinze dinars dans les six formats. Ce test technique ne mesure pas la qualité en derja.

Une note courte qui mélange arabe tunisien et français peut être reconnue dans une autre langue. Des expressions comme « زوز » ou « خمسة لاف » peuvent être mal transcrites ou rester en toutes lettres. Si le prix ou le lot manque, le commerçant doit le saisir et vérifier les trois textes. Aucune précision sur des voix tunisiennes réelles n'a été mesurée.

Pour reproduire le test audio de Playwright sans enregistrer de personne, on peut créer un échantillon depuis la racine du projet avec Windows PowerShell 5.1 et la voix anglaise Zira installée. Le fichier reste dans le dossier des modèles, hors du dépôt.

```powershell
Add-Type -AssemblyName System.Speech
$speaker = New-Object System.Speech.Synthesis.SpeechSynthesizer
try {
    $speaker.SelectVoice("Microsoft Zira Desktop")
    $speaker.SetOutputToWaveFile((Join-Path $PWD "backend\.models\synth-check.wav"))
    $speaker.Speak("Two tuna pizzas for fifteen dinars.")
} finally {
    $speaker.Dispose()
}
```

## Sources

- [Tesseract, modèles tessdata_fast](https://github.com/tesseract-ocr/tessdata_fast) sous Apache 2.0 et [tesserocr](https://github.com/sirfz/tesserocr) sous MIT.
- [Whisper Tiny multilingue au format CTranslate2](https://huggingface.co/Systran/faster-whisper-tiny) et [faster-whisper](https://github.com/SYSTRAN/faster-whisper), sous MIT.
- [Pillow](https://github.com/python-pillow/Pillow) sous MIT-CMU et [PyAV](https://github.com/PyAV-Org/PyAV) sous BSD-3-Clause.
