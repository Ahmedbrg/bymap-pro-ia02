# Évaluer le copilote

Démarrer le service puis lancer cette commande à la racine du dépôt, dans l’environnement Python du projet.

```sh
python evaluation/run.py --engine rules --images
```

Le script envoie les 20 demandes de [dix commerces fictifs](../evaluation/cases.json), puis les [huit affiches](../evaluation/images.json), à `http://127.0.0.1:8000/api/generate`. Les réponses attendues et les transcriptions de référence restent dans le script. Le paramètre `persist=false` évite de remplir l’historique. Sans `--images`, seules les demandes texte sont évaluées.

Pour comparer les moteurs, remplacer `rules` par `local`, `gemini` ou `auto` selon la configuration du service. Les appels à Gemini consomment du quota. La commande accepte `--base-url` si le serveur utilise un autre port. Ajouter `--holdout` pour inclure les [huit demandes complémentaires](../evaluation/holdout.json).

Les fichiers de [résultats](../evaluation/results/) contiennent un tableau Markdown et les prédictions en JSON pour chaque série et moteur demandé. Vérifier la ligne « Moteurs utilisés » en cas de repli. Un échec produit des fichiers suffixés `-partial` et un code de sortie 1. Il ne remplace pas le dernier rapport complet.

## Lire les résultats

- **Extraction.** Chaque demande compte six champs de même poids. La liste complète des produits compte pour un champ, puis viennent le prix en dinars, la remise, les deux dates et les conditions. Les produits sont triés. La comparaison ignore la casse, les espaces superflus et la forme des apostrophes. Les reformulations peuvent donc rester comptées comme des écarts.
- **Informations manquantes.** Le score principal porte sur les valeurs renseignées. Le tableau distingue les champs correctement laissés vides, les ajouts dans des champs absents et les valeurs différentes de la référence. Par exemple, dans T02, 30 DT est un seuil d’achat. Un prix de 30 DT serait un ajout. Les dates relatives sans repère restent vides.
- **Alertes.** Le rappel mesure les demandes trompeuses signalées par `misleading` parmi les cas annotés comme tels. Une alerte sur une demande sans formulation trompeuse compte comme une fausse alerte. Dans T03, « 2 achetées 1 offerte » explicite la contrepartie.
- **Durée et coût.** Les moyennes portent sur les réponses réussies, une requête à la fois, premier appel compris. Le chronomètre couvre l’aller-retour HTTP. Le coût API estimé en dollars exclut le matériel et l’électricité. En cas d’échec, aucun champ ni signalement ne rapporte de point.
- **Images.** Le taux d’erreur par caractère divise la somme des substitutions, suppressions et insertions minimales par la longueur totale des transcriptions de référence normalisées.

Ces exemples synthétiques servent à vérifier le comportement du service pendant le développement. Ils ne mesurent ni la qualité rédactionnelle des trois publications et du titre, ni la robustesse sur des photos réelles ou des notes vocales. Une relecture humaine reste nécessaire.

## Ce qu’a révélé la deuxième série

Les huit demandes supplémentaires ont été écrites séparément, sans consulter les règles d’extraction. Au [premier passage avec Qwen](../evaluation/results/holdout-local-first.json), le service a obtenu 43/48, dont 21/25 sur les valeurs présentes et 22/23 sur les absences. Les [règles seules](../evaluation/results/holdout-rules-first.json) ont obtenu 41/48. Dans une annonce de chaussures, la seule date suivait « إلى غاية » (« jusqu’au »). L’application l’a rangée dans la date de début. C’est à la fois un ajout dans un champ absent et une omission du champ attendu.

Après correction du repérage des dates et de la normalisation de l’arabe, les scores sont de [46/48 avec Qwen](../evaluation/results/holdout-local.md) et [45/48 avec les règles](../evaluation/results/holdout-rules.md). Cette seconde mesure réutilise les exemples vus pendant la correction. Le cas H08 illustre l’intérêt du modèle pour isoler « lunettes de soleil » dans une phrase en français et en derja latine. Sur H06, le produit conserve un début de phrase et la condition est plus courte que la référence. Ces deux écarts restent comptés.
