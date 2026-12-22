# 🎿 Pentu — Puy-Saint-Vincent + Pelvoux-Vallouise 1:1 (IGN RGE ALTI + OSM)

Prototype de jeu de ski & montagne ouverte 3D dans le navigateur (inspiré de *Steep*), reconstruit à l'**échelle réelle 1:1** (**7,9 km × 9,3 km**, vraies altitudes **1098 m Vallouise → 3188 m Massif des Écrins**) depuis les données officielles **IGN RGE ALTI** et **OpenStreetMap**, modélisé dans **Blender**, regroupant **2 vraies stations de ski reliées par leurs routes réelles** (**Puy-Saint-Vincent** + **Vallouise** + **Pelvoux-Vallouise**), avec **multijoueur P2P (max 6 joueurs)**, **2 hélicoptères 6 places à 320 km/h (cabine libre)**, **2 véhicules 4×4**, **8 motos route à 250 km/h**, **motoneiges à 170 km/h**, **10 vraies remontées mécaniques**, **2 pistolets & 2 snipers planqués dans l'église de PSV (tir allié ON)**, **36 animaux alpins** et **Téléphone GPS** !

## ▶️ Jouer en ligne

👉 **[Lancer Pentu — Puy-Saint-Vincent 1:1](https://cyran02bergerac.github.io/pentu/)**

*(Lien direct : [`mountain-park.html`](https://cyran02bergerac.github.io/pentu/mountain-park.html))*

## 👥 Multijoueur Peer-to-Peer (jusqu'à 6 joueurs)

- Clique sur **`👥 Multi (1/6)`** → **`+ Créer un salon (Max 6)`**.
- Partage le **lien d'invitation** (`?room=PSV-XXXX`) ou fais scanner le **QR Code** généré.
- **Véhicules 2 places (Conducteur + Passager)** : en multijoueur, approche-toi de la **moto route (250 km/h)** ou de la **motoneige (170 km/h)** d'un ami (même en mouvement !) et appuie sur **`F`** pour t'asseoir **en passager** derrière lui, puis **`F`** à tout moment pour sauter en ski !
- Bouton **`TP`** dans la liste des joueurs pour te téléporter directement à côté d'un ami.

## 🏔️ La vraie vallée de la Vallouise (2 stations à l'échelle 1:1)

- **Relief réel IGN RGE ALTI (`260×300`)** (`data.geopf.fr`, exact au mètre près de 1098 m en vallée jusqu'à 2749 m à La Pendine et 2954 m à La Blanche) + **123 vraies pistes** OpenStreetMap + **315 routes réelles exactes** (D4, D4A, D994E : **PSV 1800 → 1600 → 1400 → Les Alberts → Le Puy → Vallouise → Le Sarret → Pelvoux-Vallouise → Saint-Antoine**) + **419 bâtiments réels**.
- **10 vraies remontées jouables en Œufs (`F`)** :
  - **Puy-Saint-Vincent (7)** : *Les Prés*, *Crête des Bans*, *Pendine*, *Bergerie*, *Escapade*, *Rocher Noir*, *TSF Lauzes*.
  - **Pelvoux-Vallouise (3)** : *Préron* (front de neige 1250 m → 1750 m), *Crête* (1750 m → 2300 m), *Ajourdines* (Puy Aillaud).
- **2 Hélicoptères Alpins 6 places à 320 km/h (173 nœuds)** : garés côte à côte sur les héliports de **Station 1800** (`3`). Cabine ouverte avec **2 places avant + 4 places arrière** : appuie sur **`B`** pour **te lever et bouger librement** dans l'hélico (vol stationnaire auto en solo ou en plein vol derrière un ami) et viser des cibles par les portes ouvertes, **`N`** pour changer parmi les **6 places**, et **`F`** pour sauter en ski !
- **2 Véhicules 4×4 Alpins (185 km/h Turbo)** : garés à **Station 1800** et **Vallouise Village**, tout-terrain + routes de montagne, multi-passagers !
- **Faune Alpine vivante (30 animaux)** : **bouquetins, marmottes, cerfs et renards** qui se déplacent sur tout le massif, fuient à l'approche et servent aussi de cibles mobiles !
- **Église de Puy-Saint-Vincent (`⛪ Église PSV`, près de PSV 1400)** : entre par la grande porte ouverte pour trouver les **2 Pistolets** (cachés près des bancs) et les **2 Snipers** (planqués derrière l'autel, lunette 4×). **Tir allié autorisé** en multijoueur (100 HP, headshots, traceurs 3D & KO) !
- **Motos Route Sportives 2 places à 250 km/h** : **6 motos sportives** garées à la **Station 1800 (×2)**, **PSV 1400 (×2)** et **Vallouise Village (×2)** pour descendre ou remonter tous les lacets de la montagne !
- **Motoneiges 2 places à 170 km/h (`Shift` Turbo)** : **4 motoneiges** garées à la **Station 1800** + **2 motoneiges** au village de **Vallouise (1168 m)** pour rouler sur neige et hors-piste !
- **Snowpark réel (~2290 m)** + kickers et rails sur le domaine.

## 🎮 Commandes (AZERTY / QWERTY / Flèches)

| Touche | Action |
| --- | --- |
| `Z` / `Q` / `S` / `D` (ou `W`/`A`/`S`/`D` ou Flèches) | Marcher / Carve & Spin / Conduire Motos / Voler en Hélico (320 km/h) |
| `F` | **Prendre les Œufs** / **Hélicos, 4×4, Motos, Motoneiges (Conducteur & Passager)** / **Ramasser Armes (Église PSV)** |
| `B` / `N` (en Hélico) | **`B`** Se lever / bouger librement en cabine ↔ s'asseoir · **`N`** Changer de siège parmi les **6 places** |
| `Clic Gauche` / `Clic Droit` (ou `V`) | **Tirer** (tir allié ON) · **Viser / Lunette Sniper 4×** (`T` recharger · `Retour arrière / Suppr` poser l'arme) |
| `X` | Basculer **Mode À pied ↔ Mode Ski** |
| `P` | Sortir / ranger le **Téléphone GPS** (plan des pistes + position live + amis + repère 3D) |
| `Espace` / `Ctrl` ou `E` | Sauter / **Monter en Hélico** · **Descendre en Hélico** (`Ctrl`/`E`) |
| `Shift` | Sprint (à pied) · **Grab** (ski en l'air) · **Boost (Moto 250 / Motoneige 170 / Hélico 320)** |
| `S` / `↓` en l'air | Backflip (`Z` relâché puis ré-appuyé en l'air = Frontflip) |
| `1` à `7` | Téléportation (`PSV 1400` / `PSV 1600` / `PSV 1800` / `Snowpark` / `La Pendine` / `Vallouise` / `Pelvoux-Vallouise`) |
| `R` | Respawn · `C` Caméra · `Tab` Physique Newton · `M` Son |

## 🧊 Pipeline Blender + IGN

- **Récupération données IGN + OSM :** [`blender/fetch_psv_ign.py`](blender/fetch_psv_ign.py)
- **Générateur Blender :** [`blender/generate_mountain.py`](blender/generate_mountain.py)
- **Scène éditable Blender :** [`blender/mountain.blend`](blender/mountain.blend)
- **Map exportée pour le jeu :** [`assets/mountain.glb`](assets/mountain.glb)
