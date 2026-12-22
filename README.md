# ByMap Pro · Mini copilote d’offres

**Test PFE 2027 · IA-02 · Licence en génie logiciel**

Un commerçant écrit « 2 pizzas au thon pour 15 DT au total » ou envoie une photo ou une note vocale. Le copilote prépare une fiche et trois textes modifiables en français, en arabe et en derja tunisienne. Le commerçant vérifie le prix du lot, complète les dates et confirme son accord. Toutes les offres restent sur la machine.

![Éditeur avec prix du lot et aperçu en français](docs/screenshots/desktop.png)

## Essayer le parcours

1. Dans **Paramètres**, choisir **Qwen local**, puis **Nouvelle offre**. L’exemple initial utilise les règles, sans requête au modèle ni écriture dans l’historique.
2. Saisir « 2 pizzas au thon pour 15 DT au total, à partir du 08/01/2027. Sur place uniquement. » et choisir **Générer l’offre**. La date de fin reste vide.
3. Entrer le 10 janvier 2027 comme fin et corriger le prix à 16 DT. Chaque correction des champs régénère les trois textes. Pour personnaliser le style, utiliser **Modifier** en dernier.
4. Cliquer sur **Approuver l’offre**, relire les trois versions et confirmer. Dans **Historique**, comparer les 15 DT de la proposition aux 16 DT de la version approuvée et consulter le JSON.

| Avant correction | Avant accord |
| --- | --- |
| ![Date signalée à compléter](docs/screenshots/missing-date.png) | ![Relecture des publications dans les trois langues](docs/screenshots/approval.png) |

Pour essayer la photo, importer [cette affiche de pizzeria](evaluation/images/I02.png). Voir le [résultat de la lecture](docs/screenshots/photo.png) ou [l’affichage mobile en derja](docs/screenshots/mobile.png).

## Lancer sur Windows

Configuration testée avec Windows x64, Python 3.13, Node.js 26 et Edge. Exécuter les commandes suivantes dans PowerShell à la racine du projet. Le premier lancement nécessite une connexion pour les dépendances et environ 1,2 Go de modèles. Aucune clé ni carte bancaire n’est nécessaire pour le parcours local.

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --only-binary=llama-cpp-python -r requirements-local.txt -r requirements-test.txt
$env:PYTHONPATH = "backend"
.\.venv\Scripts\python.exe -m app.media
.\.venv\Scripts\python.exe -m app.local
npm.cmd --prefix frontend ci
npm.cmd --prefix frontend run build
.\Lancer.cmd
```

Ouvrir [l’application](http://127.0.0.1:8000), [la documentation de l’API](http://127.0.0.1:8000/docs) ou [l’état des moteurs](http://127.0.0.1:8000/api/health). Pour les lancements suivants, double-cliquer sur **Lancer.cmd**. Arrêter le service avec Ctrl+C. Après une modification de l’interface, relancer la commande de compilation.

Pour essayer uniquement le texte avec les règles, installer `requirements.txt` à la place des dépendances locales et sauter les deux commandes de téléchargement des modèles. Le mode `rules` permet de comparer les résultats sans LLM.

## Architecture et choix

| Étape | Rôle |
| --- | --- |
| [React et TypeScript](frontend/src/App.tsx) | La page réunit la fiche du commerce, la source et l’aperçu. Elle envoie le nom, la catégorie, la ville et la demande à `POST /api/generate`. |
| [FastAPI](backend/app/main.py) | Le serveur distribue aussi le site compilé par Vite. Pour une photo ou un vocal, [Tesseract ou Whisper Tiny](backend/app/media.py) fournit un texte que le commerçant peut corriger. |
| [Qwen et son prompt](backend/app/prompts/local.txt) | [Qwen2.5 1.5B Instruct Q4_K_M](https://huggingface.co/Qwen/Qwen2.5-1.5B-Instruct-GGUF) tourne sur CPU avec [llama-cpp-python](https://github.com/abetlen/llama-cpp-python). Il propose des fragments du texte pour les produits et conditions. Ce petit modèle permet une démo hors ligne sur un portable. |
| [Extraction et contrôle](backend/app/offers.py) | Les règles repèrent montants, seuils d’achat, remises et dates. Le service vérifie les fragments proposés par Qwen et valide la structure avec [Pydantic](backend/app/models.py). Des gabarits et un lexique produisent les textes locaux. `POST /api/compose` les recalcule après correction sans rappeler le modèle. |
| [Accord et historique](backend/app/storage.py) | SQLite garde la source textuelle, la proposition initiale, le dernier brouillon et l’heure d’accord dans `backend/offers.sqlite3`. La révision évite qu’un onglet écrase une correction récente. L’accord verrouille l’offre. |

Une date sans repère comme « ce week-end » reste à compléter. Les informations absentes figurent dans `missing`. L’approbation exige un titre, des produits, un prix ou une remise, deux dates cohérentes et une confirmation explicite. Les conditions restent facultatives sauf si l’avantage en dépend. Le serveur contrôle les textes, notamment les promesses de gratuité liée à un achat et les comparaisons de prix invérifiables. Aucune route ne publie sur ByMap.

**Gemini facultatif.** Copier [.env.example](.env.example) vers `.env` si le fichier n’existe pas, renseigner `GEMINI_API_KEY` et redémarrer. En mode `auto`, une clé configurée donne priorité à Gemini, puis viennent Qwen installé et les règles. Gemini envoie la fiche, le texte et le média éventuel à Google et propose aussi les trois publications via [ce prompt](backend/app/prompts/gemini-v1.txt). Pour rester en local, laisser la clé vide. L’[adaptateur](backend/app/gemini.py) a été testé avec des réponses simulées. Son estimation utilise le [tarif standard de Gemini 3.1 Flash-Lite](https://aistudio.google.com/docs/pricing#gemini-3.1-flash-lite), à revoir en cas de changement de modèle.

## Résultats mesurés

Les [20 demandes de 10 commerces fictifs](evaluation/cases.json) et les [8 affiches synthétiques](evaluation/images.json) ont servi au développement. Six champs sont comparés à la référence par demande, soit les produits, le prix, la remise, les deux dates et les conditions. Les ajouts comptent les champs remplis alors que la référence les laisse vides. Le temps inclut l’aller-retour HTTP local et le premier appel, sur Ryzen 7 4800H avec 16 Go de mémoire.

| Série et moteur | Valeurs présentes correctes | Absences respectées | Total correct | Ajouts | Tromperies repérées | Fausses alertes | Temps moyen | API par offre |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| [20 textes · Qwen + règles](evaluation/results/text-local.md) | 55/55 | 65/65 | 120/120 | 0 | 4/4 | 0 | 3,036 s | 0 $ |
| [20 textes · règles](evaluation/results/text-rules.md) | 55/55 | 65/65 | 120/120 | 0 | 4/4 | 0 | 4,6 ms | 0 $ |
| [8 images · OCR + Qwen + règles](evaluation/results/images-local.md) | 30/30 | 18/18 | 48/48 | 0 | 1/1 | 0 | 4,434 s | 0 $ |
| [8 images · OCR + règles](evaluation/results/images-rules.md) | 30/30 | 18/18 | 48/48 | 0 | 1/1 | 0 | 100,6 ms | 0 $ |
| [8 textes supplémentaires · Qwen + règles](evaluation/results/holdout-local.md) | 23/25 | 23/23 | 46/48 | 0 | 1/1 | 0 | 4,631 s | 0 $ |
| [8 textes supplémentaires · règles](evaluation/results/holdout-rules.md) | 22/25 | 23/23 | 45/48 | 0 | 1/1 | 0 | 3,0 ms | 0 $ |

**Ce que change le modèle.** Sur les 20 textes de développement, les règles suffisent et sont plus rapides. Sur les huit demandes supplémentaires, Qwen aide à isoler « lunettes de soleil » dans une phrase mixte. Le [premier essai](evaluation/results/holdout-local-first.json) donnait 43/48 avec un ajout. Après correction de l’expression arabe « إلى غاية », le même lot atteint 46/48. Les deux écarts restants concernent le produit et la condition d’une offre de jus. Ces scores décrivent les exemples testés. Ils ne mesurent ni le titre, ni le style, ni la satisfaction des commerçants. Le coût API local est de **0 $/mois** pour 20 offres (hors électricité et matériel) ; avec l’option Gemini Flash-Lite (~0,0008 $/offre), 20 offres/mois coûteraient environ 0,016 $, et `/api/compose` évite tout nouvel appel LLM lors des corrections du commerçant.

### Reproduire les mesures

Laisser le serveur ouvert et utiliser un deuxième terminal à la racine. Le [script](evaluation/run.py) envoie les demandes sans les réponses attendues et sans créer d’offres dans l’historique. Chaque exécution complète remplace les rapports correspondants dans [evaluation/results](evaluation/results/).

```powershell
.\.venv\Scripts\python.exe evaluation/run.py --engine local --images --holdout
.\.venv\Scripts\python.exe evaluation/run.py --engine rules --images --holdout
.\.venv\Scripts\python.exe -m pytest -q
Set-Location frontend
.\node_modules\.bin\playwright.cmd test
```

Les tests d’interface utilisent une base distincte sur le port 8020. Les tests nécessitant des modèles absents ou un [échantillon vocal synthétique](docs/media.md) sont ignorés si ces ressources manquent. Voir [la méthode et les premiers résultats](docs/evaluation.md).

## Limites et sources

- Le prototype vise une offre à la fois. Les noms inconnus peuvent rester dans la langue de départ. Les règles de modération ne couvrent pas toutes les reformulations. Une personne doit vérifier les textes et les chiffres.
- L’OCR a fait une erreur d’espacement sur 449 caractères. Le test de la voix synthétique en anglais vérifie le parcours technique. La précision sur des enregistrements tunisiens reste à mesurer. Voir [formats, essais et licences des modèles](docs/media.md).
- Le service est local et sans authentification. Les fichiers d’origine ne sont pas conservés en base. Les transcriptions y restent. Utiliser des données fictives et garder le serveur sur la boucle locale.
- Les noms, annonces et affiches ont été créés pour le test. La carte est décorative. Les [sources visuelles et licences](docs/visuels.md) incluent les polices, les icônes et l’illustration d’accueil. Ce prototype indépendant reprend l’univers de ByMap.

## Usage de l’IA

J’ai utilisé des assistants d’IA pour analyser le sujet, discuter des meilleures solutions possibles et challenger l’architecture du projet (approche hybride règles + LLM local, garde-fous et séparation entre génération et recomposition). Ils m’ont également aidé à accélérer le développement, préparer les cas de test et d’évaluation, auditer les cas limites, et améliorer la qualité du code ainsi que les performances de l’application (recomposition locale sans rappel du modèle, optimisation des ressources). Un outil de génération d’images a produit l’illustration d’accueil des pizzas. Toutes les mesures proviennent de requêtes réelles exécutées sur le service local, et aucun test utilisateur avec des commerçants réels n’a été réalisé.
