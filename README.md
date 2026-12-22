# 🎿 Pentu — Monde Ouvert 1:1 Grand Écrins → Lac de Serre-Ponçon

Jeu de ski, d'hoverboard hypersonique, de conduite & d'aviation en monde ouvert 3D dans le navigateur (inspiré de *Steep*), reconstruit à l'**échelle réelle 1:1 par 50 chunks dynamiques (`5×10`)** (**33,2 km × 68,7 km**, vraies altitudes **656 m → 4049 m** : du **Col du Galibier** et la **Barre des Écrins** jusqu'au **Lac de Serre-Ponçon**) depuis les données officielles **IGN RGE ALTI** et **OpenStreetMap**, modélisé dans **Blender** !

## ▶️ Jouer en ligne

👉 **[Lancer Pentu — Grand Écrins → Lac de Serre-Ponçon 1:1](https://cyran02bergerac.github.io/pentu/)**

*(Lien direct : [`mountain-park.html`](https://cyran02bergerac.github.io/pentu/mountain-park.html))*

## 🎡 Roue des Sports (`X`) — Ski Alpin & Overboard 2 000 km/h !

Appuie sur **`X`** (ou clique sur **`🎡 Sports`**) pour ouvrir la **Roue des Sports radiale** façon *Steep* :
- **🎿 1 · Ski Alpin** — Physique Newton, carving, snowpark, rails, flips & grabs.
- **🛸 2 · Overboard (2 000 km/h · Mach 1.62 !)** — Hoverboard antigravité futuriste à propulseurs plasma qui lévite au-dessus de la neige, des routes **et de l'eau turquoise du Lac de Serre-Ponçon** ! Maintiens **`Z` + `Shift`** pour déclencher l'**Hyper-Turbo jusqu'à 2 000 km/h** (traversée Galibier → Serre-Ponçon en ~2 min !), `Espace` pour des super-sauts antigravité, synchronisé en multijoueur P2P !
- **🚶 3 · À Pied** — Exploration des villages, église, héliports, armes & véhicules.

## 👥 Multijoueur Peer-to-Peer (jusqu'à 6 joueurs)

- Clique sur **`👥 Multi (1/6)`** → **`+ Créer un salon (Max 6)`**.
- Partage le **lien d'invitation** (`?room=PSV-XXXX`) ou fais scanner le **QR Code** généré.
- **Véhicules multi-places (Conducteur / Pilote + Passagers)** : monte avec **`F`** dans l'**Avion TBM 960 (600 km/h)**, l'**Hélico 6 places (320 km/h)**, le **4×4 (185 km/h)**, la **Moto route (250 km/h)** ou la **Motoneige (170 km/h)** d'un ami, puis **`F`** à tout moment pour sauter en ski !
- Bouton **`TP`** dans la liste des joueurs pour te téléporter directement à côté d'un ami.

## 🏔️ 33 × 69 km des Écrins au Lac de Serre-Ponçon par 50 Chunks (échelle 1:1)

- **Streaming dynamique par 50 chunks (`assets/chunks/chunk_{cx}_{cz}.glb`)** avec préchargement directionnel haute vitesse (fluide même à 2 000 km/h !).
- **Données réelles IGN RGE ALTI (`480×880`) + OpenStreetMap** : **1 030 vraies pistes**, **6 688 routes carrossables exactes** (N94 + **Pont de Savines-le-Lac** surélevé au-dessus de l'eau, D1091, D902 Galibier, D4, D994E) avec chaussée plate 3D + talus.
- **🌊 Lac de Serre-Ponçon 3D (780 m)** : plan d'eau turquoise brillant de la baie d'Embrun au **Barrage de Serre-Ponçon** en passant par **Savines-le-Lac** et la **Chapelle Saint-Michel**, plages dorées, praticable en Overboard !
- **30 vraies remontées mécaniques jouables (`F`)** :
  - **Puy-Saint-Vincent (7)**, **Pelvoux-Vallouise (3)**, **Serre Chevalier Vallée (13)**, **La Grave · La Meije (2)** (*Glaciers de La Meije I* & *Signal*), **Risoul / Forêt Blanche (2)** (*Mélézet R4*, *Platte de la Nonne R5*), **Les Orres (2)** (*Prélongis*, *Pousterle*) & **Réallon (1)** (*Chabrières*).
- **✈️ 3 Avions Turbopropulseurs Daher TBM 960 (600 km/h · 324 kt)** : sur les **Altiports de Vallouise (`6`)**, **Briançon (`8`)** et **Embrun / Serre-Ponçon (`17`)**.
- **🚁 2 Hélicoptères Alpins 6 places (320 km/h · 173 kt)** : cabine ouverte (`B` debout libre / `N` 6 places) à **Station 1800 (`3`)**.
- **🚙 2 Véhicules 4×4 (185 km/h)** · **🏍️ Motos Route 250 km/h** (PSV, Vallouise, Pelvoux, Serre Chevalier, Lautaret, Galibier, La Grave, Risoul, Embrun, Savines-le-Lac) · **🛵 Motoneiges 170 km/h**.
- **🦌 Faune Alpine vivante** (bouquetins, marmottes, cerfs, renards) · **⛪ Église de Puy-Saint-Vincent** avec **2 Pistolets & 2 Snipers 4×** (tir allié ON).

## 🎮 Commandes (AZERTY / QWERTY / Flèches)

| Touche | Action |
| --- | --- |
| `X` | Ouvrir la **Roue des Sports** (`1` Ski · `2` **Overboard 2 000 km/h** · `3` À pied) |
| `Z` / `Q` / `S` / `D` (ou Flèches) | Carve / **Overboard** / Conduire Motos & 4×4 / Gaz, Frein & Virages (Avion 600 · Hélico 320) |
| `Shift` | **Hyper-Turbo Overboard 2 000 km/h** · Turbo Avion 600 / Hélico 320 / Moto 250 / Motoneige 170 · Grab (ski) |
| `F` | **Remontées (30)** / **Avions, Hélicos, 4×4, Motos, Motoneiges (Pilote & Passager)** / **Armes (Église PSV)** / **Sauter en ski** |
| `B` / `N` (en Hélico) | **`B`** Se lever / bouger librement en cabine ↔ s'asseoir · **`N`** Changer de place (1–6) |
| `Clic Gauche` / `Clic Droit` (ou `V`) | **Tirer** (tir allié ON) · **Viser / Lunette Sniper 4×** (`T` recharger · `⌫`/`Suppr` poser l'arme) |
| `P` | **Téléphone GPS** (relief IGN 33×69 km + Lac de Serre-Ponçon turquoise + pistes + routes + amis + repère 3D) |
| `Espace` / `Ctrl` ou `E` | Sauter / **Super-Saut Overboard** · **Monter / Cabrer** & **Descendre / Piquer** (Avion & Hélico) |
| `📍 Lieux ▾` (ou `1` à `7`) | Menu déroulant des **18 destinations** (PSV, Vallouise, Pelvoux, Serre Chevalier, Lautaret, Galibier, La Grave, **Risoul**, **Les Orres**, **Embrun**, **🌊 Lac de Serre-Ponçon**) |
| `R` | Respawn · `C` Caméra · `Tab` Physique Newton · `M` Son |

## 🧊 Pipeline Blender + IGN

- **Données IGN + OSM (33×69 km) :** [`blender/fetch_world_chunks.py`](blender/fetch_world_chunks.py)
- **Générateur Blender 50 chunks (`5×10`) :** [`blender/build_world_chunks.py`](blender/build_world_chunks.py)
- **Export carte GPS téléphone :** [`blender/export_map_json.py`](blender/export_map_json.py)
- **Manifeste & chunks 3D :** [`assets/world-manifest.json`](assets/world-manifest.json) + `assets/chunks/chunk_*.glb`
