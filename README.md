# 🎿 Pentu — Monde Ouvert 1:1 Écrins · Puy-Saint-Vincent · Pelvoux · Serre Chevalier

Jeu de ski & montagne ouverte 3D dans le navigateur (inspiré de *Steep*), reconstruit à l'**échelle réelle 1:1 par 16 chunks dynamiques (`4×4`)** (**19,9 km × 22,7 km**, vraies altitudes **973 m → 3604 m**) depuis les données officielles **IGN RGE ALTI** et **OpenStreetMap**, modélisé dans **Blender**, regroupant **6 stations/villages reliés par leurs vraies routes (N94, D1091, D4, D994E)** : **Puy-Saint-Vincent**, **Vallouise**, **Pelvoux-Vallouise**, **Briançon**, **Chantemerle**, **Villeneuve** et **Le Monêtier-les-Bains** !

## ▶️ Jouer en ligne

👉 **[Lancer Pentu — Puy-Saint-Vincent 1:1](https://cyran02bergerac.github.io/pentu/)**

*(Lien direct : [`mountain-park.html`](https://cyran02bergerac.github.io/pentu/mountain-park.html))*

## 👥 Multijoueur Peer-to-Peer (jusqu'à 6 joueurs)

- Clique sur **`👥 Multi (1/6)`** → **`+ Créer un salon (Max 6)`**.
- Partage le **lien d'invitation** (`?room=PSV-XXXX`) ou fais scanner le **QR Code** généré.
- **Véhicules 2 places (Conducteur + Passager)** : en multijoueur, approche-toi de la **moto route (250 km/h)** ou de la **motoneige (170 km/h)** d'un ami (même en mouvement !) et appuie sur **`F`** pour t'asseoir **en passager** derrière lui, puis **`F`** à tout moment pour sauter en ski !
- Bouton **`TP`** dans la liste des joueurs pour te téléporter directement à côté d'un ami.

## 🏔️ Deux vallées alpines complètes par Chunks (échelle 1:1)

- **Streaming dynamique par 16 chunks (`assets/chunks/chunk_{cx}_{cz}.glb`)** : seuls les chunks autour du joueur (`3×3`) sont chargés en mémoire, pour explorer **20 × 23 km** à 60 FPS !
- **Données réelles IGN RGE ALTI (`440×500`) + OpenStreetMap** : **529 vraies pistes**, **2 254 routes carrossables exactes** (D4, D994E, N94, D1091 entre **PSV → Vallouise → Pelvoux → L'Argentière → Briançon → Chantemerle → Villeneuve → Le Monêtier**) avec chaussée plate 3D + talus.
- **23 vraies remontées mécaniques jouables (`F`)** :
  - **Puy-Saint-Vincent (7)** : *Les Prés*, *Crête des Bans*, *Pendine*, *Bergerie*, *Escapade*, *Rocher Noir*, *TSF Lauzes*.
  - **Pelvoux-Vallouise (3)** : *Préron*, *Crête* (2300 m), *Ajourdines*.
  - **Serre Chevalier Vallée (13)** : *Prorel 1 & 2* (Briançon), *Rocher Blanc*, *TCD10 Ratier* & *Téléphérique Serre Chevalier* (Chantemerle), *Combes*, *TCD4 Aravet*, *TCD10 Pontillas*, *Casse du Bœuf*, *Vallons* (Villeneuve), *Bachas*, *Yret* (2830 m) & *Eychauda* (Le Monêtier-les-Bains).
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
| `📍 Lieux ▾` (ou `1` à `7`) | Menu déroulant des **11 destinations** (PSV, Vallouise, Pelvoux-Vallouise, Briançon, Chantemerle, Villeneuve, Le Monêtier) |
| `R` | Respawn · `C` Caméra · `Tab` Physique Newton · `M` Son |

## 🧊 Pipeline Blender + IGN

- **Récupération données IGN + OSM (2 vallées) :** [`blender/fetch_world_chunks.py`](blender/fetch_world_chunks.py)
- **Générateur Blender 16 chunks :** [`blender/build_world_chunks.py`](blender/build_world_chunks.py)
- **Manifeste & chunks 3D :** [`assets/world-manifest.json`](assets/world-manifest.json) + `assets/chunks/chunk_*.glb`
