<p align="center"><img src="docs/icon.png" width="96" alt="Icône Android Mirror"></p>

# Android Mirror

Interface Windows (Python/Tkinter) pour afficher et contrôler un téléphone Android sur le PC, basée sur [scrcpy](https://github.com/Genymobile/scrcpy).

![Onglet Écran](docs/ecran.png)

## Fonctionnalités

- **Miroir intégré** dans la fenêtre de l'application, ou dans une fenêtre séparée / plein écran (mode présentation).
- **USB ou Wi-Fi** : mode classique `adb tcpip` ou appairage sans câble Android 11+ (`adb pair`), mémoire des dernières IP.
- **Plusieurs appareils** : liste avec le modèle (« Pixel 7 · USB »), actualisation automatique.
- **Profils par téléphone** : nom personnalisé, réglages de miroir propres à chaque téléphone, reconnexion Wi-Fi automatique (voir [Profils](#profils)).
- **Source** : écran ou caméra (avant/arrière), son du téléphone ou micro, écran virtuel, lancement direct d'une application.
- **Application dans sa fenêtre** : liste déroulante des applications du téléphone (`scrcpy --list-apps`, recherche par nom, sans accents ni casse) et bouton *Ouvrir l'application dans sa fenêtre* : écran virtuel **redimensionnable** (`--new-display --flex-display`) dans une fenêtre séparée, le téléphone reste utilisable. Un nom saisi (« Firefox ») devient la recherche par nom de scrcpy (`?Firefox`).
- **Options avancées** (scrcpy 5, cartes repliables fermées par défaut, badge « N réglages » quand une carte est modifiée) : *Vidéo avancée* (décodage GPU/processeur `--hwdec`, codec H.264/H.265/AV1/VP8/VP9, encodeur listé par `--list-encoders`), *Caméra* (lampe, zoom initial, taille, images/s, haute vitesse ; caméras et tailles listées), *Écran et orientation* (écran à afficher `--display-id` listé par `--list-displays`, recadrage, orientations de capture / d'affichage / d'enregistrement, fenêtre sans bordure, proportions libres, ajustement, couleur des bandes), *Audio avancé* (codec, son gardé sur le téléphone `--audio-dup`, tampon), *Manette et OTG* (manette UHID, contrôle sans débogage USB), *Alimentation* (`--keep-active`, délai de veille, extinction à la fermeture, ne pas allumer l'écran), *Dépannage*. Chaque contrôle est grisé avec la raison en infobulle si l'option manque au scrcpy installé, si la version d'Android ne la permet pas ou si un autre réglage la rend sans effet ; les combinaisons refusées par scrcpy sont filtrées avec un message dans le journal (voir [Options avancées](#options-avancées)).
- **Commandes rapides** (barre repliable à droite du miroir, onglet Écran) : Retour, Accueil, Applications récentes, volume, couper/rétablir le son (média), notifications, réglages rapides, Marche/Arrêt (menu : verrouiller, redémarrer, redémarrer en recovery, éteindre — avec confirmation), écran du téléphone éteint/rallumé, rotation, presse-papiers, ouvrir les captures, sans connaître les raccourcis scrcpy (voir [Raccourcis](#raccourcis)). **Android TV** : télécommande (croix directionnelle, OK, Menu, Lecture/Pause, volume).
- **Tous les Android 5.0+ et Android TV** : les caractéristiques de l'appareil sont lues et les options adaptées (voir [Compatibilité](#compatibilité)).
- **Entrées** : clavier physique (UHID recommandé, bonne disposition AZERTY), souris, mode lecture seule. Un clic dans le miroir intégré lui donne le clavier ; un clic ailleurs dans l'application le reprend.
- **Enregistrement** MP4/MKV avec bouton STOP (fichier finalisé proprement) et indicateur REC : pendant un miroir intégré, celui-ci est relancé avec l'enregistrement (courte reconnexion) puis sans à l'arrêt ; sans miroir, enregistrement en arrière-plan sans fenêtre. Capture d'écran (enregistrée sur le PC) ; bouton dossier et lien « Ouvrir » vers les captures et vidéos.
- **Fichiers** : installer un APK, envoyer des fichiers dans `/sdcard/Download/`, par les boutons ou par **glisser-déposer** depuis l'Explorateur sur la fenêtre : `.apk` → `adb install -r`, autres fichiers et dossiers → `adb push` vers `/sdcard/Download/` (appareil sélectionné). Plusieurs éléments sont traités l'un après l'autre (« Envoi 2/5 : photo.jpg… » dans la barre d'état et le journal) avec un récapitulatif à la fin ; les paquets fractionnés `.apks`/`.xapk` ne sont pas pris en charge. Déposé sur le miroir intégré, un fichier est traité par scrcpy lui-même (APK installé, autre fichier envoyé).
- **Partage de connexion internet (USB)** : le téléphone utilise la connexion du PC par le câble (reverse tethering avec [gnirehtet](https://github.com/Genymobile/gnirehtet), téléchargé à la demande), bouton Activer/Désactiver et indicateur « Internet partagé » (voir [Partage de connexion](#partage-de-connexion-internet-usb)).
- **Mise à jour de scrcpy intégrée** : téléchargement depuis GitHub, vérification SHA-256, restauration automatique en cas d'échec.
- **Diagnostic** : détection des erreurs courantes (appareil non autorisé, hors ligne, ADB…) avec solutions.
- Thème sombre style Windows 11, compatible écrans haute résolution, réglages sauvegardés automatiquement.

| Configuration | Diagnostic |
|---|---|
| ![Configuration](docs/configuration.png) | ![Diagnostic](docs/diagnostic.png) |

## Installation

1. Téléchargez `Android-Mirror.exe` depuis la page [Releases](../../releases) (un seul fichier, aucune installation requise ; vous pouvez le renommer).
2. Lancez-le. **SmartScreen** peut afficher « Windows a protégé votre ordinateur » (exe non signé) : cliquez sur **Informations complémentaires** › **Exécuter quand même**.
3. Au premier démarrage, cliquez sur **Installer scrcpy** (téléchargé dans `%LOCALAPPDATA%\AndroidMirror\scrcpy\`).
4. Facultatif : onglet **Diagnostic** › carte **Installation** › **Installer sur ce PC**. L'exe est copié dans `%LOCALAPPDATA%\Programs\Android Mirror\` (hors OneDrive) et un raccourci est ajouté au menu Démarrer ; l'application propose ensuite de se relancer depuis ce nouvel emplacement. L'exe téléchargé peut alors être supprimé.

La carte **Installation** permet aussi de créer ou supprimer les raccourcis **Bureau** et **menu Démarrer**, de mettre à jour la copie installée (lancer le nouvel exe téléchargé puis **Mettre à jour la copie installée**) et de **Désinstaller** : raccourcis et exe installé sont supprimés à la fermeture de l'application ; les réglages (`%LOCALAPPDATA%\AndroidMirror\`) sont conservés, sauf si vous cochez « supprimer aussi mes réglages ». La version de l'application est affichée dans l'onglet Aide (carte *À propos*).

L'exe est autonome (`--onefile`) : à chaque lancement il se décompresse dans un dossier temporaire, d'où un démarrage de une à quelques secondes.

### Mises à jour

- **Application** : au démarrage de l'exe, Android Mirror interroge au plus une fois par 24 h la dernière release GitHub (`asel-hue/android-mirror`). Si une version plus récente existe, un bandeau « Android Mirror X.Y.Z est disponible » propose **Mettre à jour** (il ne passe jamais devant une erreur). Recherche manuelle : onglet **Diagnostic** › carte *Mise à jour d'Android Mirror* › **Rechercher une mise à jour de l'application** ; la case « Rechercher automatiquement… » désactive la vérification au démarrage (aucune vérification depuis les sources).
- **Installation** : après confirmation (refusée pendant un enregistrement), l'exe de la release est téléchargé dans un dossier temporaire et son **SHA-256 est vérifié** (champ `digest` fourni par l'API GitHub, sinon `SHA256SUMS.txt` de la release). Sans somme de contrôle, rien n'est installé automatiquement : l'application propose d'ouvrir la page de la release. Le miroir est arrêté, l'application se ferme, puis un petit script remplace l'exe lancé (copie `.old` restaurée si la copie échoue), relance la nouvelle version et supprime le dossier temporaire (journal : `logs\mise_a_jour.log` du dossier des données). Si l'exe est dans un dossier non inscriptible (ex. `Program Files`), un message l'indique : téléchargez la nouvelle version à la main ou utilisez **Installer sur ce PC**.
- **scrcpy** : onglet Diagnostic › carte *Mise à jour de scrcpy* (téléchargement depuis GitHub, vérification SHA-256, restauration en cas d'échec).
- Option de test : la variable d'environnement `ANDROID_MIRROR_UPDATE_URL` remplace l'URL de l'API GitHub (ex. `http://127.0.0.1:8000/latest.json`, JSON au format de l'API *releases/latest*) ; les téléchargements en `http://` ne sont acceptés qu'avec elle.

### Où sont les données ?

Rien n'est écrit à côté de l'exe (qui peut se trouver dans un dossier synchronisé par OneDrive) :

| Données | Emplacement par défaut |
|---|---|
| Configuration (`config.ini` : réglages, profils des téléphones, dernières IP), scrcpy/adb, journaux | `%LOCALAPPDATA%\AndroidMirror\` |
| gnirehtet (partage de connexion, téléchargé à la demande) | `%LOCALAPPDATA%\AndroidMirror\gnirehtet\` |
| Enregistrements vidéo | `Vidéos\Android Mirror\` |
| Captures d'écran | `Images\Android Mirror\` |

Si les dossiers Vidéos / Images sont redirigés vers OneDrive (sauvegarde des dossiers OneDrive), les enregistrements et captures vont dans `%LOCALAPPDATA%\AndroidMirror\recordings\` et `screenshots\` pour ne pas envoyer l'écran du téléphone dans le cloud. Les deux dossiers se changent dans l'onglet Configuration (carte *Enregistrement*, boutons **Parcourir…** et **Dossier des captures…**). L'onglet Aide (carte *Emplacements*) affiche le dossier des données (bouton **Ouvrir le dossier des données**).

**Mode portable** : créez un fichier vide `portable.txt` à côté de l'exe (ou un fichier `portable` dans `AndroidMirror_data\`) pour tout garder dans `AndroidMirror_data\` à côté de l'exe (ancien comportement, clé USB…).

**Migration** : au premier lancement d'une version récente, si un ancien `AndroidMirror_data\` existe à côté de l'exe (et sans mode portable), `config.ini` et `scrcpy\` sont **copiés** vers `%LOCALAPPDATA%\AndroidMirror\` (le dossier d'enregistrement qui pointait dans l'ancien dossier est remplacé par le nouveau défaut). Les anciens enregistrements et captures ne sont pas déplacés. Un fichier `MIGRATED_TO.txt` est écrit dans l'ancien dossier, qui peut ensuite être supprimé (après avoir récupéré les vidéos à conserver). Si scrcpy n'a pas pu être copié, il reste utilisé depuis l'ancien dossier.

### Préparer le téléphone

1. **Mode développeur** : Paramètres › À propos du téléphone › touchez 7 fois « Numéro de build ».
2. **Débogage USB** : Paramètres › Options pour les développeurs › activez « Débogage USB » (et « Débogage sans fil » pour le Wi-Fi).
3. Branchez le câble et acceptez « Autoriser le débogage USB » sur le téléphone (cochez « Toujours autoriser »).

## Profils

Chaque téléphone a son **profil**, enregistré dans `config.ini` (sections `[profile:<clé>]`, à côté des réglages globaux : un seul fichier, sauvegardé automatiquement, copié tel quel par la migration et le mode portable).

- **Identification** : la clé est le serial USB. En Wi-Fi le serial « IP:port » change : l'application lit `ro.serialno` (`adb shell getprop ro.serialno`, lecture seule) pour retrouver le profil du même téléphone et mémorise la correspondance ; si la lecture échoue, le profil est associé au modèle.
- **Réglages par téléphone** : résolution max, débit, FPS max, éteindre l'écran, rester éveillé, afficher les touches, son (désactivé / source), source vidéo et caméra, écran virtuel et sa taille, application à lancer, clavier, souris, lecture seule et les options avancées du téléphone (codec, encodeur, caméra, écran affiché, recadrage, orientations, audio, manette, alimentation… : liste `PROFILE_SETTINGS` de `profiles.py`). Restent **globaux** : dossiers d'enregistrement et de captures, plein écran, toujours au premier plan, touche MOD, mises à jour, décodage vidéo et apparence de la fenêtre scrcpy (`config.ADVANCED_GLOBAL`). Le profil mémorise aussi les caractéristiques de l'appareil (voir [Compatibilité](#compatibilité)).
- **Changement d'appareil** : à la sélection d'un téléphone (liste ou sélecteur de l'onglet Écran), son profil est chargé dans l'onglet Configuration (« Réglages de : Pixel pro ») et les modifications y sont enregistrées. Sans téléphone prêt, ou tant qu'un appareil Wi-Fi n'est pas identifié, c'est le **profil par défaut** (section `[settings]`).
- **Nouveau téléphone / migration** : un téléphone vu pour la première fois reçoit une copie du profil par défaut. Au premier lancement de cette version, les réglages existants deviennent ce profil par défaut : le premier téléphone retrouve donc exactement ses réglages.
- **Renommer…** : nom affiché dans la liste, la barre d'état, l'onglet Écran et le Diagnostic. **Oublier ce téléphone** (après confirmation) supprime nom, réglages et dernière adresse Wi-Fi ; le téléphone, s'il est branché, repart des réglages par défaut.
- **Reconnexion Wi-Fi automatique** (case dans la carte *Appareils* et dans le dialogue *Connexion Wi-Fi*) : après une connexion Wi-Fi réussie, l'adresse `IP:port` est mémorisée dans le profil. Si la case est cochée et que le téléphone est absent, l'application lance `adb connect IP:port` en arrière-plan au démarrage puis lors de l'actualisation automatique : au plus une tentative toutes les 30 s par téléphone, intervalle doublé à chaque échec (jusqu'à 10 min), une seule ligne dans le journal par série d'échecs. `adb tcpip` n'est **jamais** lancé automatiquement : le mode Wi-Fi doit avoir été activé une fois (mode classique) ou le débogage sans fil doit être actif sur le téléphone (le port change alors à chaque activation).

## Compatibilité

À la sélection d'un appareil, Android Mirror lit en arrière-plan (une fois par session, lecture seule : `adb shell "getprop; echo __FEATURES__; pm list features"`) sa version d'Android, son modèle, s'il s'agit d'**Android TV** (`ro.build.characteristics` contient `tv`, ou fonctionnalité `android.software.leanback`) et s'il a une caméra ; le résultat est mémorisé dans son profil (`caps_*`). Les options sont adaptées (logique dans `capabilities.py`) :

| Fonction | Minimum | Sinon |
|---|---|---|
| scrcpy | Android 5.0 (API 21) | message clair, lancement refusé |
| Son transféré au PC | Android 11 (API 30) | `--no-audio` automatique (message dans le journal) |
| Source audio « Lecture » | Android 13 (API 33) | sortie audio |
| Caméra | Android 12 (API 31) et caméra présente | écran affiché |
| Écran virtuel (`--new-display`) | Android 10 (API 29) | option ignorée |
| Clavier / souris UHID | Android 9 (API 28, seuil prudent : non documenté) | SDK |
| Manette UHID (`--gamepad=uhid`) | Android 9 (même seuil) | manette désactivée |
| Son aussi sur le téléphone (`--audio-dup`) | Android 13 (API 33, implique la source « Lecture ») | option ignorée |
| Écran virtuel redimensionnable (`--flex-display`) | Android 10 et scrcpy 5 | écran virtuel fixe (ancien scrcpy) |

Les options indisponibles sont grisées dans Configuration avec l'infobulle « Nécessite Android X ». **AOA** n'est plus proposé : sous Windows il ne fonctionne qu'en mode OTG, sans miroir (« --keyboard=aoa and --mouse=aoa may only work in OTG mode », reconnu par le diagnostic) ; une ancienne valeur `aoa` devient `uhid`.

**Android TV** : le panneau de droite devient une télécommande (Haut/Bas/Gauche/Droite/OK = `KEYCODE_DPAD_*` 19/20/21/22/23, Menu 82, Accueil, Retour, Lecture/Pause 85, volume, muet) ; notifications et réglages rapides sont masqués (pas de barre d'état sur TV) et l'état vide indique « Android TV ».

## Options avancées

Logique pure dans `scrcpy_cmd.py` (commande) et `device_lists.py` (listes), interface dans `ui_advanced.py`. Noms et valeurs repris de `scrcpy --help` (5.0.1) ; une option absente du scrcpy installé est retirée de la commande (un seul avertissement) et grisée dans l'interface. Combinaisons refusées par scrcpy et gérées par l'application (messages vérifiés sur scrcpy 5.0.1) :

| Combinaison | Comportement |
|---|---|
| Caméra + écran virtuel / redimensionnable / écran à afficher / recadrage | ignorés (source écran uniquement) |
| `--flex-display` sans écran virtuel | non transmis (« can only be applied to displays created with --new-display ») |
| `--flex-display` + lecture seule | écran virtuel fixe (« -n/--no-control is not compatible with -x/--flex-display », vu sur le téléphone) |
| Écran à afficher + écran virtuel | écran à afficher ignoré |
| Taille de capture caméra + résolution max. | résolution max. ignorée |
| Haute vitesse sans images/s de la caméra | ignoré (avertissement) |
| Lecture seule + `--keep-active`, `--power-off-on-close`, manette, application à lancer | retirés (« Cannot … if control is disabled ») |
| `--keep-active` + `--stay-awake` | `--stay-awake` retiré ; les deux cases se décochent mutuellement |
| `--audio-dup` | force `--audio-source=playback` ; ignoré sans audio |
| Audio RAW + enregistrement MP4 | codec par défaut pour l'enregistrement |
| VP8 + enregistrement MP4 | codec vidéo par défaut pour l'enregistrement (« Recording to MP4 container does not support VP8 video ») |
| Décodage GPU forcé (`--hwdec=d3d11va`) + enregistrement sans fenêtre | non transmis (« Hardware decoding requires video playback ») |
| Recadrage + écran virtuel redimensionnable | recadrage ignoré (« --crop is not compatible with -x/--flex-display ») |
| OTG | commande dédiée : `--otg`, serial USB, manette en AOA, touche MOD, fenêtre ; ni vidéo, ni audio, ni adb |

Listes lues sur le téléphone (bouton ↻, en arrière-plan, mises en cache par appareil pour la session) : `--list-apps`, `--list-displays`, `--list-cameras`, `--list-camera-sizes`, `--list-encoders` (lecture seule ; exemples réels dans `tests/data/list_*.txt`).

**Mode OTG** (« Contrôle sans débogage USB ») : avertissement avant lancement (pas de vidéo ni de son, USB uniquement, pilote WinUSB via Zadig requis sous Windows). scrcpy arrête le serveur adb : l'application coupe le miroir intégré, met en pause la détection des appareils et les commandes adb jusqu'à la fermeture de la fenêtre OTG, puis actualise la liste.

Non exposées : `--pause-on-exit` (pas de console dans l'application), `--tcpip` (le Wi-Fi est déjà géré avec les profils et la reconnexion automatique), `--orientation` (raccourci des deux orientations proposées séparément).

## Partage de connexion internet (USB)

Onglet **Configuration** › carte repliable *Partage de connexion internet (USB)* : le téléphone sélectionné navigue avec la connexion du PC (Ethernet, Wi-Fi du PC, VPN d'entreprise…) par le câble USB, sans Wi-Fi ni données mobiles. L'outil est [gnirehtet](https://github.com/Genymobile/gnirehtet) de Genymobile (licence Apache 2.0) : un VPN local sur le téléphone envoie le trafic, par le tunnel `adb reverse`, à un relais qui tourne sur le PC.

- **Installation à la demande** : bouton **Installer le partage de connexion** (une fois). L'archive `gnirehtet-rust-win64-v2.5.1.zip` (≈ 870 Ko, contient `gnirehtet.exe` et `gnirehtet.apk`) est téléchargée en HTTPS depuis la dernière release GitHub, sa taille et son **SHA-256** sont vérifiés (champ `digest` de l'API GitHub s'il existe, sinon somme publiée dans `SHA256SUMS.txt` de la release et dans le README de gnirehtet, connue de l'application pour la v2.5.1 ; sans somme, rien n'est installé), puis extraite avec la protection zip-slip dans `%LOCALAPPDATA%\AndroidMirror\gnirehtet\`. Si l'API GitHub ne répond pas, la release 2.5.1 (dernière publiée, projet en maintenance) est utilisée.
- **Activer** lance `gnirehtet run <serial>` (options `-d` DNS et `-r` routes si renseignées) dans une console cachée, avec l'adb de l'application (variable `ADB`) et l'APK téléchargé (`GNIREHTET_APK`). Sa sortie est dans le journal (préfixe `gnirehtet:`). L'état est affiché dans la carte (Démarrage…, Actif · Pixel 7, En attente) et dans la barre d'état (**Internet partagé**, cliquable).
- **Premier lancement** : gnirehtet installe son application sur le téléphone (`adb install`) et Android demande **d'autoriser une connexion VPN** : touchez OK. Pendant le partage, une **icône de clé** est affichée dans la barre d'état du téléphone. Si aucun client ne se connecte en 30 s, un message propose la cause probable (autorisation VPN refusée, autre VPN actif).
- **USB uniquement** : le bouton est grisé pour un appareil connecté en Wi-Fi. Android 5.0 minimum. IPv4 seulement (TCP et UDP).
- **Pare-feu** : le relais écoute sur `127.0.0.1:31416` (accès local) ; si le pare-feu Windows demande une autorisation pour gnirehtet, acceptez-la.
- **Arrêt** : **Désactiver** envoie Ctrl+C à gnirehtet, qui retire lui-même le VPN du téléphone (`gnirehtet stop` est lancé en plus si l'arrêt n'est pas propre ou si gnirehtet se ferme seul). Arrêt automatique à la fermeture de l'application, au débranchement du téléphone, avant l'installation/mise à jour de scrcpy (adb.exe remplacé) et avant le mode OTG (adb arrêté). Après **Redémarrer ADB**, `gnirehtet tunnel` rétablit le tunnel.
- **Options** : serveurs DNS (`-d`, défaut 8.8.8.8) et routes (`-r`, défaut tout le trafic `0.0.0.0/0`, ex. `192.168.0.0/16` pour ne router que le réseau de l'entreprise), réglages du PC enregistrés dans `config.ini` (`tether_dns`, `tether_routes`).
- **Erreurs reconnues** (Diagnostic) : port 31416 déjà utilisé (autre gnirehtet), application non installée sur le téléphone (installation refusée, « Installer via USB »), autorisation VPN refusée, Android trop ancien.

## Raccourcis

| Dans l'application | |
|---|---|
| `F5` | Actualiser les appareils |
| `Ctrl+L` | Lancer en fenêtre séparée |
| `Ctrl+E` | Lancer dans l'application |
| `Ctrl+B` / `Ctrl+H` / `Ctrl+S` | Retour / Accueil / Applications récentes |
| `Ctrl+Haut` / `Ctrl+Bas` | Volume + / − |
| `Ctrl+N` | Ouvrir les notifications |
| `Ctrl+P` | Marche/Arrêt (verrouiller l'écran) |
| `Ctrl+R` | Pivoter l'écran du téléphone (pendant le miroir) |

Ces raccourcis agissent quand la fenêtre d'Android Mirror a le focus (pas le miroir : après un clic dans le miroir intégré, les touches vont au téléphone), et pas dans un champ de saisie. Ils reprennent les boutons de la barre **Commandes** de l'onglet Écran (repliable, état mémorisé dans `config.ini`, clé `quick_panel_open`) :

- touches Android et volet via adb sur l'appareil sélectionné, en arrière-plan (`input keyevent 4/3/24/25/26`, `cmd statusbar expand-notifications | expand-settings | collapse`) ; le journal n'est renseigné qu'en cas d'erreur ;
- Applications récentes : avec la navigation par gestes (Android 11+), l'app reproduit le geste « balayer depuis le bas et maintenir » (`input motionevent`) ; sinon `input keyevent 187`. Sur Android 16+, les touches 187 et 312 injectées par adb n'ouvrent plus l'aperçu (vérifié sur Pixel 7, Android 17) ;
- couper le son : `KEYCODE_VOLUME_MUTE` (164) ne coupe pas le média ; le bouton lit le volume média (`cmd media_session volume --stream 3 --get`, « volume is N in range [0..M] »), le met à 0 en mémorisant N, puis le restaure au clic suivant (icône et infobulle indiquent l'état ; `media volume` avant Android 8). Si le son est transféré au PC par scrcpy, l'infobulle le signale ;
- rotation (`MOD+R`), écran du téléphone éteint / rallumé (`MOD+O` / `MOD+Maj+O`) : le raccourci scrcpy est posté à la fenêtre du miroir lancé par l'application (intégré ou séparé), avec la touche MOD configurée ; boutons inactifs sans miroir (aucun réglage système de rotation n'est modifié) ;
- presse-papiers du PC → téléphone : `MOD+Maj+V` pendant le miroir, sinon `adb shell input text` pour du texte ASCII simple (500 caractères au plus, sans retour à la ligne) ;
- source **caméra** : boutons *Lampe* (bascule `MOD+T` / `MOD+Maj+T`) et *Zoom −/+* (`MOD+Bas` / `MOD+Haut`), actifs pendant le miroir et hors lecture seule.

Dans la fenêtre scrcpy, la touche de raccourci (MOD) est **Alt gauche** par défaut (ex. `Alt+F` plein écran, `Alt+H` accueil, `Alt+B` retour). Voir l'onglet Aide.

## Lancer depuis les sources / construire l'exe

Prérequis : Python 3.10+ (Tkinter inclus), Windows 10/11. Aucune dépendance d'exécution.

```powershell
python src\AndroidMirror.pyw
```

Depuis les sources, les données suivent la même règle que l'exe (`%LOCALAPPDATA%\AndroidMirror`). La variable d'environnement `ANDROID_MIRROR_DATA` force un autre dossier (chemin absolu, ou relatif au dossier de l'application : `ANDROID_MIRROR_DATA=AndroidMirror_data` redonne l'ancien comportement, données à la racine du dépôt) ; enregistrements et captures vont alors dans ce dossier. Les tests redirigent toutes les données vers des dossiers temporaires.

Tests (pytest) :

```powershell
python -m pip install -r requirements-dev.txt
python -m pytest -q
```

Construire l'exécutable portable (PyInstaller) :

```powershell
src\CREER_EXE_PORTABLE.bat
```

Le script génère d'abord les métadonnées Windows de l'exe (`python tools\make_version_file.py` → `build\version_info.txt`, passé à PyInstaller par `--version-file`) : description, produit, éditeur et version, lue dans `src/android_mirror/__init__.py` (`__version__`, source unique). Pour une nouvelle version, modifiez `__version__` puis créez le tag `v<version>`. L'exe est construit sans compression UPX (`--noupx`, évite des faux positifs antivirus).

À chaque tag `v*` poussé sur GitHub, le workflow *Release* lance les tests, construit l'exe et l'ajoute à la release du tag sous le nom stable `Android-Mirror.exe`, avec `SHA256SUMS.txt` (utilisé par la mise à jour intégrée).

## Structure

```
src/AndroidMirror.pyw          point d'entrée (sources et exe)
src/android_mirror/            package de l'application
  main.py                      main() : DPI, icône, journal de plantage, boucle Tk
  app.py                       classe ScrcpyGUI (fenêtre, état, configuration)
  ui_tabs.py, ui_devices.py,   parties de l'interface (mixins de ScrcpyGUI) :
  ui_mirror.py, ui_updates.py,   onglets, appareils/Wi-Fi, lancement/enregistrement,
  ui_diagnostic.py, embed.py     mise à jour, diagnostic, intégration Win32 (recalage après
                                 rotation, focus clavier du miroir)
  ui_install.py                carte Installation (onglet Diagnostic)
  ui_selfupdate.py             mise à jour de l'application : bandeau, carte, installation
  selfupdate.py                releases GitHub de l'app : asset, SHA-256, délai 24 h, script .cmd
  install.py                   installation légère : copie de l'exe, raccourcis, désinstallation
  theme.py                     thème Fluent sombre, DPI, icônes, infobulles
  paths.py                     dossier de l'app, données (LOCALAPPDATA/portable), ressources
  migration.py                 copie de l'ancien AndroidMirror_data au premier lancement
  config.py                    lecture/écriture/migration de config.ini
  adb.py, scrcpy_cmd.py        commandes adb et scrcpy (fonctions pures ; OTG, application dans sa fenêtre)
  device_lists.py              analyse de scrcpy --list-apps/-displays/-cameras/-camera-sizes/-encoders
  ui_advanced.py               cartes « Options avancées », listes de l'appareil, OTG
  profiles.py                  profils par téléphone, correspondance Wi-Fi (ro.serialno), reconnexion
  ui_profiles.py               profils dans l'interface : chargement, Renommer/Oublier, adb connect auto
  capabilities.py              caractéristiques de l'appareil (SDK, TV, caméra), options adaptées,
                               touche Applications récentes, volume média (muet/son)
  quickactions.py              commandes rapides : actions téléphone et Android TV, input text, MOD+…
  ui_quickactions.py           barre de commandes rapides (onglet Écran) et raccourcis Ctrl+H, Ctrl+B…
  transfers.py                 transferts APK/fichiers : classement, commandes, file d'attente
  dragdrop.py                  glisser-déposer Win32 (DragAcceptFiles, WM_DROPFILES, ctypes)
  win32.py                     constantes Win32, fenêtres d'un processus, envoi de touches (PostMessage)
  updater.py, process.py       mise à jour de scrcpy, lancement/arrêt propre
  diagnostics.py               erreurs connues et solutions
  reverse_tethering.py         partage de connexion (gnirehtet) : release, SHA-256, commandes, sortie
  ui_tethering.py              carte « Partage de connexion internet (USB) », indicateur, arrêt propre
src/CREER_EXE_PORTABLE.bat     build de l'exe (PyInstaller)
tools/make_version_file.py     métadonnées de l'exe (--version-file) depuis __version__
tests/                         tests pytest
.github/workflows/             CI (tests) et release (exe sur les tags v*)
icon.ico, icon_512.png         icône (exe, fenêtre, barre des tâches)
AIDE.html                      aide détaillée
docs/                          captures du README
```

Les données ne sont pas dans le dépôt : voir [Où sont les données ?](#où-sont-les-données-) (`AndroidMirror_data/`, utilisé en mode portable ou avec `ANDROID_MIRROR_DATA`, est ignoré par git).

## Crédits

Le miroir est assuré par [scrcpy](https://github.com/Genymobile/scrcpy) (Genymobile, licence Apache 2.0), téléchargé séparément par l'application.

Le partage de connexion utilise [gnirehtet](https://github.com/Genymobile/gnirehtet) (Copyright © 2017 Genymobile, [licence Apache 2.0](https://www.apache.org/licenses/LICENSE-2.0)), téléchargé séparément à la demande depuis ses releases GitHub et non modifié.
