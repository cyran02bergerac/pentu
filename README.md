# 🎿 Pentu — Monde Ouvert 1:1 Grand Écrins · PSV · Serre Chevalier · Galibier · La Grave

Jeu de ski, conduite & aviation en monde ouvert 3D dans le navigateur (inspiré de *Steep*), reconstruit à l'**échelle réelle 1:1 par 25 chunks dynamiques (`5×5`)** (**30,8 km × 31,8 km**, vraies altitudes **973 m → 4064 m** incluant la **Barre des Écrins 4102 m** et le **Grand Pic de la Meije 3982 m**) depuis les données officielles **IGN RGE ALTI** et **OpenStreetMap**, modélisé dans **Blender** !

Relie **4 vallées et cols mythiques** par leurs **vraies routes (N94, D1091, D902, D4, D994E)** : **Puy-Saint-Vincent**, **Vallouise**, **Pelvoux-Vallouise**, **Briançon**, **Chantemerle**, **Villeneuve**, **Le Monêtier-les-Bains**, le **Col du Lautaret (2058 m)**, le **Col du Galibier (2642 m)** et **La Grave – Glaciers de La Meije** !

## ▶️ Jouer en ligne

👉 **[Lancer Pentu — Grand Écrins 1:1](https://cyran02bergerac.github.io/pentu/)**

*(Lien direct : [`mountain-park.html`](https://cyran02bergerac.github.io/pentu/mountain-park.html))*

## 👥 Multijoueur Peer-to-Peer (jusqu'à 6 joueurs)

- Clique sur **`👥 Multi (1/6)`** → **`+ Créer un salon (Max 6)`**.
- Partage le **lien d'invitation** (`?room=PSV-XXXX`) ou fais scanner le **QR Code** généré.
- **Véhicules multi-places (Conducteur / Pilote + Passagers)** : approche-toi de l'**Avion TBM 960 (600 km/h)**, de l'**Hélico 6 places (320 km/h)**, du **4×4 (185 km/h)**, de la **Moto route (250 km/h)** ou de la **Motoneige (170 km/h)** d'un ami et appuie sur **`F`** pour monter en passager, puis **`F`** à tout moment pour sauter en ski !
- Bouton **`TP`** dans la liste des joueurs pour te téléporter directement à côté d'un ami.

## 🏔️ Grand Massif des Écrins par 25 Chunks (échelle 1:1)

- **Streaming dynamique par 25 chunks (`assets/chunks/chunk_{cx}_{cz}.glb`)** : seuls les chunks autour du joueur (`3×3`) sont chargés en mémoire, pour explorer **31 × 32 km** à 60 FPS !
- **Données réelles IGN RGE ALTI (`500×520`) + OpenStreetMap** : **573 vraies pistes**, **2 708 routes carrossables exactes** (D4, D994E, N94, D1091, D902 entre **PSV → Vallouise → Pelvoux → Briançon → Serre Chevalier → Col du Lautaret → Col du Galibier → La Grave**) avec chaussée plate 3D + talus.
- **25 vraies remontées mécaniques jouables (`F`)** :
  - **Puy-Saint-Vincent (7)** : *Les Prés*, *Crête des Bans*, *Pendine*, *Bergerie*, *Escapade*, *Rocher Noir*, *TSF Lauzes*.
  - **Pelvoux-Vallouise (3)** : *Préron*, *Crête* (2300 m), *Ajourdines*.
  - **Serre Chevalier Vallée (13)** : *Prorel 1 & 2* (Briançon), *Rocher Blanc*, *TCD10 Ratier* & *Téléphérique Serre Chevalier* (Chantemerle), *Combes*, *TCD4 Aravet*, *TCD10 Pontillas*, *Casse du Bœuf*, *Vallons* (Villeneuve), *Bachas*, *Yret* (2830 m) & *Eychauda* (Le Monêtier-les-Bains).
  - **La Grave · La Meije (2)** : *Téléphérique des Glaciers de La Meije I* (1480 m → 2421 m) & *Signal* (Le Chazelet).
- **✈️ 2 Avions Turbopropulseurs Daher TBM 960 à 600 km/h (324 nœuds !)** : stationnés sur les **Altiports de Vallouise (`6`)** et **Briançon (`8`)** avec pistes 3D dédiées. Traversée de Vallouise au Col du Galibier ou à La Grave en **~2 minutes**, virages inclinés jusqu'à 52°, plafond à **4 900 m** au-dessus de la Barre des Écrins et de La Meije, et saut en ski en plein vol (`F`) !
- **🚁 2 Hélicoptères Alpins 6 places à 320 km/h (173 nœuds)** : garés côte à côte sur les héliports de **Station 1800** (`3`). Cabine ouverte avec **2 places avant + 4 places arrière** : appuie sur **`B`** pour **te lever et bouger librement** dans l'hélico et viser des cibles par les portes ouvertes, **`N`** pour changer parmi les **6 places**, et **`F`** pour sauter en ski !
- **🚙 2 Véhicules 4×4 Alpins (185 km/h Turbo)** : garés à **Station 1800** et **Vallouise Village**, tout-terrain + routes de montagne, multi-passagers.
- **🏍️ Motos Route Sportives 2 places à 250 km/h** : garées à **PSV 1800**, **PSV 1400**, **Vallouise**, **Pelvoux**, **Serre Chevalier**, **Col du Lautaret**, **Col du Galibier** et **La Grave** pour gravir ou dévaler tous les cols !
- **🛵 Motoneiges 2 places à 170 km/h (`Shift` Turbo)** : garées à **Station 1800** et **Vallouise** pour rouler sur neige et hors-piste.
- **🦌 Faune Alpine vivante (36+ animaux)** : **bouquetins, marmottes, cerfs et renards** qui parcourent le massif, fuient à l'approche et servent aussi de cibles mobiles.
- **⛪ Église de Puy-Saint-Vincent (près de PSV 1400)** : entre par la grande porte ouverte pour trouver les **2 Pistolets** et **2 Snipers** (lunette 4×). **Tir allié autorisé** en multijoueur (100 HP, headshots, traceurs 3D & KO) !
- **Snowpark réel (~2290 m)** + kickers et rails sur le domaine.

## 🎮 Commandes (AZERTY / QWERTY / Flèches)

| Touche | Action |
| --- | --- |
| `Z` / `Q` / `S` / `D` (ou `W`/`A`/`S`/`D` ou Flèches) | Marcher / Carve & Spin / Conduire Motos & 4×4 / Gaz, Frein & Virages (Avion 600 km/h · Hélico 320 km/h) |
| `F` | **Prendre les Œufs** / **Avions TBM 960, Hélicos, 4×4, Motos, Motoneiges (Pilote & Passager)** / **Ramasser Armes (Église PSV)** / **Sauter en ski en vol** |
| `B` / `N` (en Hélico) | **`B`** Se lever / bouger librement en cabine ↔ s'asseoir · **`N`** Changer de siège parmi les **6 places** |
| `Clic Gauche` / `Clic Droit` (ou `V`) | **Tirer** (tir allié ON) · **Viser / Lunette Sniper 4×** (`T` recharger · `Retour arrière / Suppr` poser l'arme) |
| `X` | Basculer **Mode À pied ↔ Mode Ski** |
| `P` | Sortir / ranger le **Téléphone GPS** (plan IGN 31×32 km + pistes + routes + cols + position live + amis + repère 3D) |
| `Espace` / `Ctrl` ou `E` | Sauter · **Cabrer / Monter (Avion & Hélico)** · **Piquer / Descendre** (`Ctrl`/`E`) |
| `Shift` | Sprint (à pied) · **Grab** (ski en l'air) · **Turbo (Avion 600 / Hélico 320 / Moto 250 / 4×4 185 / Motoneige 170)** |
| `S` / `↓` en l'air | Backflip (`Z` relâché puis ré-appuyé en l'air = Frontflip) |
| `📍 Lieux ▾` (ou `1` à `7`) | Menu déroulant des **14 destinations** (PSV, Vallouise + Altiport, Pelvoux, Briançon + Altiport, Chantemerle, Villeneuve, Le Monêtier, **Col du Lautaret**, **Col du Galibier**, **La Grave – La Meije**) |
| `R` | Respawn · `C` Caméra · `Tab` Physique Newton · `M` Son |

## 🧊 Pipeline Blender + IGN

- **Récupération données IGN + OSM (Grand Écrins 31×32 km) :** [`blender/fetch_world_chunks.py`](blender/fetch_world_chunks.py)
- **Générateur Blender 25 chunks (`5×5`) :** [`blender/build_world_chunks.py`](blender/build_world_chunks.py)
- **Export carte GPS téléphone :** [`blender/export_map_json.py`](blender/export_map_json.py)
- **Manifeste & chunks 3D :** [`assets/world-manifest.json`](assets/world-manifest.json) + `assets/chunks/chunk_*.glb`
