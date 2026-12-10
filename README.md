# Collant

Ce projet est une petite application de post-it pour le bureau Linux afin de garder des notes rapides sous les yeux pendant que l’on travaille. Chaque note est une vraie fenêtre que l’on peut déplacer et redimensionner, et que l’on peut passer en « toujours au-dessus » des autres fenêtres avec un raccourci clavier, ou remettre comme une fenêtre normale.

On peut en ouvrir autant que l’on veut, y coller du texte, des listes à cocher et des captures d’écran.

## Fonctionnalités

- Notes redimensionnables par les bords ou par le coin corné en bas à droite, déplaçables par la barre du haut ;
- Mode « toujours au-dessus » activable note par note (Ctrl+T ou l’icône punaise), la punaise devient alors rouge et reste affichée ;
- Mise en forme Markdown à la volée : on tape `# `, `- `, `[ ] `, `**gras**`… et la note se met en forme tout de suite ;
- Captures d’écran directement dans la note, par l’intermédiaire de l’outil de capture du bureau (sélection d’une zone, d’une fenêtre ou de l’écran) ;
- Collage d’images depuis le presse-papier (Ctrl+V) et glisser-déposer de fichiers image ;
- Les images s’adaptent à la largeur de la note quand on la redimensionne, et un double-clic sur une image l’ouvre en grand ;
- Listes à cocher (Ctrl+L), gras, italique, souligné et barré ;
- Liens cliquables (Ctrl+clic), collage de Markdown déjà mis en forme et copie d’une note en Markdown ;
- Huit couleurs, réglage de l’opacité et taille du texte (Ctrl+molette) ;
- Repli d’une note pour n’en garder que la barre de titre (double-clic sur la barre) ;
- Raccourcis clavier globaux pour créer une note, l’épingler ou faire une capture sans avoir Collant au premier plan ;
- Une calculatrice NumWorks dans un post-it, compilée à partir du code source officiel (voir plus bas) ;
- Sauvegarde automatique, et corbeille des 30 dernières notes supprimées.

## Markdown

Collant n’a pas de mode édition et de mode aperçu séparés. En effet, la note reste du texte mis en forme, et la syntaxe Markdown sert simplement de raccourci pour la mettre en forme : dès que l’on tape l’espace ou le caractère de fermeture, la syntaxe disparaît et la mise en forme s’applique. Si la transformation n’était pas voulue, Ctrl+Z la retire et redonne le texte tel qu’il a été tapé.

Voici les syntaxes reconnues :

| On tape | On obtient |
|---|---|
| `# `, `## `, `### ` en début de ligne | un titre, du plus grand au plus petit |
| `- `, `* ` ou `+ ` | une liste à puces |
| `1. ` | une liste numérotée |
| `[ ] ` ou `[x] ` | une case à cocher, vide ou cochée |
| `> ` | une citation |
| `**gras**` ou `__gras__` | du gras |
| `*italique*` ou `_italique_` | de l’italique |
| `~~barré~~` | du barré |
| `` `code` `` | du code |
| `---` puis Entrée | une ligne de séparation |
| `https://…` puis espace | un lien, que l’on ouvre avec Ctrl+clic |

De plus, Retour arrière au début d’un titre ou d’une citation la remet en texte normal, et Entrée sur une ligne vide de liste ou de citation permet d’en sortir. Quand on colle du texte qui ressemble à du Markdown (un README par exemple), il est directement mis en forme. À l’inverse, Ctrl+Maj+C copie la note en Markdown, et Ctrl+Maj+V colle sans aucune mise en forme. Pour le collage et l’export, Collant utilise le parseur Markdown déjà inclus dans Qt, ce qui évite d’ajouter une dépendance. Le rappel de toutes ces syntaxes est aussi disponible dans le menu « … », rubrique Markdown.

## Calculatrice NumWorks

Collant peut afficher la calculatrice graphique NumWorks dans un post-it, avec le même cadre que les notes. Il ne s’agit pas de la page web de l’émulateur : on récupère le code source d’Epsilon (le logiciel des calculatrices NumWorks, publié sur GitHub), et on compile son simulateur Linux directement sur votre machine. Pour ce faire, il suffit de lancer une fois :

```bash
collant --build-calc
```

Cette commande télécharge le code source (environ 60 Mo), installe les outils Python de compilation dans un environnement à part, puis compile le simulateur, ce qui prend quelques minutes. S’il manque des paquets, la commande les liste avec la ligne `dnf` ou `apt` à lancer. Le programme obtenu est rangé dans `~/.local/share/collant/numworks/`, et `collant --remove-calc` le supprime avec son code source.

Ensuite, la calculatrice s’ouvre avec le bouton calculatrice d’une note, Ctrl+K dans une note, Super+Maj+C n’importe où, ou `collant calc`. Elle s’ouvre épinglée au-dessus des autres fenêtres, et le menu « … » permet de passer en thème sombre ou de la redémarrer.

Pour l’intégrer, Collant lance le simulateur et retrouve sa fenêtre X11 grâce à son numéro de processus. Cette fenêtre reste un programme à part : Collant lui enlève sa bordure, la rattache au post-it et la retire de la barre des tâches, puis la pose pile sous la barre du post-it et la fait suivre quand on le déplace ou le redimensionne. J’ai d’abord essayé de la placer directement à l’intérieur du post-it (le principe du protocole XEmbed), mais GNOME ne pouvait alors plus déplacer le post-it, et la calculatrice s’éteignait quand on changeait le mode « toujours au-dessus ». Le simulateur utilise environ 18 Mo de mémoire. Masquer le post-it garde les calculs en cours, et « Fermer » dans le menu arrête le simulateur pour libérer cette mémoire.

Le code d’Epsilon appartient à NumWorks (tous droits réservés) et NumWorks est une marque déposée. C’est pour cela que Collant ne contient ni ce code ni le programme compilé : tout est téléchargé depuis le dépôt officiel et compilé chez vous, pour votre usage personnel.

## Installation

Collant est écrit en Python avec Qt (par l’intermédiaire de PySide6). Il vous faudra donc Python 3.10 ou plus récent. Pour l’installer, le plus simple est de passer par pipx, qui installe l’application dans son propre environnement sans toucher au reste du système :

```bash
pipx install git+https://github.com/PortableStick/collant
```

Ensuite, il suffit de lancer :

```bash
collant
```

Pour plus de praticité, vous pouvez aussi l’ajouter au menu des applications et le lancer à l’ouverture de session :

```bash
collant --menu-entry --autostart on
```

## Raccourcis clavier globaux

Sous Wayland, une application ne peut pas écouter le clavier quand elle n’a pas le focus. Pour contourner cette limite, on demande au bureau de lancer une commande `collant …` sur un raccourci, et l’instance déjà ouverte reçoit cette commande. Sous GNOME, cette commande ajoute tout automatiquement :

```bash
collant --install-shortcuts
```

Voici les raccourcis ajoutés :

| Raccourci | Action |
|---|---|
| Super+Maj+N | Nouvelle note |
| Super+Maj+P | Toujours au-dessus (sur la dernière note utilisée) |
| Super+Maj+S | Nouvelle note avec une capture d’écran |
| Super+Maj+H | Afficher / masquer toutes les notes |
| Super+Maj+C | Calculatrice NumWorks |

Ils sont ensuite modifiables dans Paramètres > Clavier > Raccourcis personnalisés, et `collant --remove-shortcuts` les retire. Sur un autre bureau (KDE, XFCE…), il faut créer ces raccourcis à la main dans les réglages du clavier, avec les commandes `collant new`, `collant top`, `collant capture`, `collant toggle` et `collant calc`.

## Raccourcis dans une note

| Raccourci | Action |
|---|---|
| Ctrl+N | Nouvelle note |
| Ctrl+T | Toujours au-dessus / fenêtre normale |
| Ctrl+Maj+S | Capture d’écran dans la note |
| Ctrl+V | Coller du texte, du Markdown ou une image |
| Ctrl+Maj+V | Coller sans mise en forme |
| Ctrl+Maj+C | Copier la note en Markdown |
| Ctrl+clic | Ouvrir un lien |
| Ctrl+L | Ligne à cocher |
| Ctrl+B / I / U | Gras / italique / souligné |
| Ctrl+Maj+X | Barré |
| Ctrl+1 à Ctrl+8 | Couleur de la note |
| Ctrl+molette, Ctrl+plus / moins / 0 | Taille du texte |
| Ctrl+R | Replier / déplier |
| Ctrl+K | Calculatrice NumWorks |
| Ctrl+W | Masquer la note |
| Ctrl+Maj+Suppr | Supprimer la note |

Pour garder les notes discrètes, les boutons de la barre du haut n’apparaissent qu’au survol de la note ou quand elle a le focus. Le clic droit sur la barre du haut (ou le bouton « … ») ouvre le menu avec les couleurs, l’opacité et la restauration de la dernière note supprimée. Un clic molette sur la barre masque la note.

## Commandes

```
collant            affiche toutes les notes (en crée une s'il n'y en a pas)
collant new        nouvelle note
collant capture    nouvelle note avec une capture d'écran
collant top        bascule « toujours au-dessus » sur la dernière note utilisée
collant toggle     affiche / masque toutes les notes
collant show       affiche toutes les notes
collant hide       masque toutes les notes
collant calc       ouvre / masque la calculatrice NumWorks
collant restore    restaure la dernière note supprimée
collant quit       ferme Collant
```

## Comment ça marche

Premièrement, une seule instance de Collant tourne à la fois. Quand on relance la commande, cette dernière envoie simplement l’ordre à l’instance déjà ouverte par le biais d’un socket local, puis se ferme. C’est ce qui permet aux raccourcis globaux de fonctionner.

Ensuite, le mode « toujours au-dessus » pose un problème sous Wayland : le protocole ne laisse pas une application décider seule de rester au premier plan. J’ai donc choisi de faire tourner Collant par XWayland (la couche de compatibilité X11 de Wayland), où GNOME et KDE respectent cette demande. Ce choix est fait automatiquement au lancement. Si vous préférez du Wayland natif, l’option `--native-wayland` existe, mais le mode « toujours au-dessus » ne marchera alors plus sous GNOME.

Pour les captures, Collant passe par le portail XDG (xdg-desktop-portal, c’est-à-dire l’interface standard des bureaux Linux pour ce genre d’action). C’est donc l’outil de capture habituel du bureau qui s’ouvre, ce qui marche aussi bien sous Wayland que sous X11. La note se cache le temps de la capture afin de ne pas gêner la sélection.

Pour finir, les notes sont enregistrées dans `~/.local/share/collant/` : un fichier `notes.json` pour le contenu et la position de chaque note, et un dossier `images/` pour les captures.

## Pistes d’amélioration

- Recherche dans toutes les notes ;
- Rappels à une heure donnée ;
- Synchronisation entre plusieurs ordinateurs ;
- Export d’une note en image ;
- Barre verticale à gauche des citations (Qt ne permet pas de bordure sur un paragraphe, elles sont donc pour l’instant en retrait et en italique).

## Licence

MIT
