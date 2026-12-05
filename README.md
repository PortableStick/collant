# Collant

Ce projet est une petite application de post-it pour le bureau Linux afin de garder des notes rapides sous les yeux pendant que l’on travaille. Chaque note est une vraie fenêtre que l’on peut déplacer et redimensionner, et que l’on peut passer en « toujours au-dessus » des autres fenêtres avec un raccourci clavier, ou remettre comme une fenêtre normale.

On peut en ouvrir autant que l’on veut, y coller du texte, des listes à cocher et des captures d’écran.

## Fonctionnalités

- Notes redimensionnables par les bords ou par le coin en bas à droite, déplaçables par la barre du haut ;
- Mode « toujours au-dessus » activable note par note (Ctrl+T ou l’icône punaise), la note épinglée a alors un contour rouge ;
- Captures d’écran directement dans la note, par l’intermédiaire de l’outil de capture du bureau (sélection d’une zone, d’une fenêtre ou de l’écran) ;
- Collage d’images depuis le presse-papier (Ctrl+V) et glisser-déposer de fichiers image ;
- Les images s’adaptent à la largeur de la note quand on la redimensionne, et un double-clic sur une image l’ouvre en grand ;
- Listes à cocher (Ctrl+L), gras, italique, souligné et barré ;
- Huit couleurs, réglage de l’opacité et taille du texte (Ctrl+molette) ;
- Repli d’une note pour n’en garder que la barre de titre (double-clic sur la barre) ;
- Raccourcis clavier globaux pour créer une note, l’épingler ou faire une capture sans avoir Collant au premier plan ;
- Sauvegarde automatique, et corbeille des 30 dernières notes supprimées.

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

Ils sont ensuite modifiables dans Paramètres > Clavier > Raccourcis personnalisés, et `collant --remove-shortcuts` les retire. Sur un autre bureau (KDE, XFCE…), il faut créer ces raccourcis à la main dans les réglages du clavier, avec les commandes `collant new`, `collant top`, `collant capture` et `collant toggle`.

## Raccourcis dans une note

| Raccourci | Action |
|---|---|
| Ctrl+N | Nouvelle note |
| Ctrl+T | Toujours au-dessus / fenêtre normale |
| Ctrl+Maj+S | Capture d’écran dans la note |
| Ctrl+V | Coller du texte ou une image |
| Ctrl+L | Ligne à cocher |
| Ctrl+B / I / U | Gras / italique / souligné |
| Ctrl+Maj+X | Barré |
| Ctrl+1 à Ctrl+8 | Couleur de la note |
| Ctrl+molette, Ctrl+plus / moins / 0 | Taille du texte |
| Ctrl+R | Replier / déplier |
| Ctrl+W | Masquer la note |
| Ctrl+Maj+Suppr | Supprimer la note |

Le clic droit sur la barre du haut (ou le bouton « … ») ouvre le menu avec les couleurs, l’opacité et la restauration de la dernière note supprimée. Un clic molette sur la barre masque la note.

## Commandes

```
collant            affiche toutes les notes (en crée une s'il n'y en a pas)
collant new        nouvelle note
collant capture    nouvelle note avec une capture d'écran
collant top        bascule « toujours au-dessus » sur la dernière note utilisée
collant toggle     affiche / masque toutes les notes
collant show       affiche toutes les notes
collant hide       masque toutes les notes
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
- Export d’une note en Markdown ou en image.

## Licence

MIT
