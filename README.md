# 🎿 Pentu — Puy-Saint-Vincent 1:1 (IGN RGE ALTI + OSM)

Prototype de jeu de ski & montagne ouverte 3D dans le navigateur (inspiré de *Steep*), reconstruit à l'**échelle réelle 1:1** (**6,0 km × 6,7 km**, vraies altitudes **1100 m Vallouise → 2749 m La Pendine**) depuis les données officielles **IGN RGE ALTI** et **OpenStreetMap**, modélisé dans **Blender**, avec **routes de montagne complètes jusqu'au village de Vallouise**, **multijoueur P2P (max 6 joueurs)**, **7 vraies remontées mécaniques**, **motos route sportives 2 places à 250 km/h**, **motoneiges 2 places à 170 km/h**, **mode passager**, **mode à pied** et **Téléphone GPS** !

## ▶️ Jouer en ligne

👉 **[Lancer Pentu — Puy-Saint-Vincent 1:1](https://cyran02bergerac.github.io/pentu/)**

*(Lien direct : [`mountain-park.html`](https://cyran02bergerac.github.io/pentu/mountain-park.html))*

## 👥 Multijoueur Peer-to-Peer (jusqu'à 6 joueurs)

- Clique sur **`👥 Multi (1/6)`** → **`+ Créer un salon (Max 6)`**.
- Partage le **lien d'invitation** (`?room=PSV-XXXX`) ou fais scanner le **QR Code** généré.
- **Véhicules 2 places (Conducteur + Passager)** : en multijoueur, approche-toi de la **moto route (250 km/h)** ou de la **motoneige (170 km/h)** d'un ami (même en mouvement !) et appuie sur **`F`** pour t'asseoir **en passager** derrière lui, puis **`F`** à tout moment pour sauter en ski !
- Bouton **`TP`** dans la liste des joueurs pour te téléporter directement à côté d'un ami.

## 🏔️ Le vrai massif de Puy-Saint-Vincent (échelle 1:1)

- **Relief réel IGN RGE ALTI** (`data.geopf.fr`, exact au mètre près de 1100 m en vallée de Vallouise jusqu'à 2749 m à La Pendine) + **95 vraies pistes** OpenStreetMap + **routes de montagne réelles** (lacets 1800 → 1600 → 1400 → Les Alberts → Le Puy → **Vallouise Village**) + **520+ bâtiments réels** et le clocher de Vallouise.
- **7 vraies remontées jouables en Œufs (`F`)** : *Les Prés*, *Crête des Bans*, *Pendine*, *Bergerie*, *Escapade*, *Rocher Noir* et *TSF Lauzes* (`Espace` = Turbo en cabine).
- **Motos Route Sportives 2 places à 250 km/h (`Shift` Turbo)** : **6 motos sportives** (inclinaison en virage, roues qui tournent, gros freinage, son 4-cylindres) garées à la **Station 1800 (×2)**, **PSV 1400 (×2)** et **Vallouise Village (×2)** pour descendre ou remonter tous les lacets de la montagne !
- **Motoneiges 2 places à 170 km/h (`Shift` Turbo)** : **4 motoneiges** garées à la **Station 1800** + **2 motoneiges** au village de **Vallouise (1168 m)** pour rouler sur neige et hors-piste !
- **Snowpark réel (~2290 m)** + kickers et rails sur le domaine.

## 🎮 Commandes (AZERTY / QWERTY / Flèches)

| Touche | Action |
| --- | --- |
| `Z` / `Q` / `S` / `D` (ou `W`/`A`/`S`/`D` ou Flèches) | Marcher / Carve & Spin / Conduire Moto Route & Motoneige |
| `F` | **Prendre les Œufs** / **Conduire ou monter en Passager (Moto Route / Motoneige)** / **Sauter en ski** |
| `X` | Basculer **Mode À pied ↔ Mode Ski** |
| `P` | Sortir / ranger le **Téléphone GPS** (plan des pistes + position live + amis + repère 3D) |
| `Espace` | Sauter (instantané, maintenir = plus haut) / **Turbo Télécabine** |
| `Shift` / `E` | Sprint (à pied) · **Grab** (ski en l'air) · **Turbo 250 km/h (Moto Route) / 170 km/h (Motoneige)** |
| `S` / `↓` en l'air | Backflip (`Z` relâché puis ré-appuyé en l'air = Frontflip) |
| `1` `2` `3` `4` `5` `6` | Téléportation (`PSV 1400` / `PSV 1600` / `PSV 1800 Motos` / `Snowpark` / `La Pendine` / `Vallouise`) |
| `R` | Respawn · `C` Caméra · `Tab` Physique Newton · `M` Son |

## 🧊 Pipeline Blender + IGN

- **Récupération données IGN + OSM :** [`blender/fetch_psv_ign.py`](blender/fetch_psv_ign.py)
- **Générateur Blender :** [`blender/generate_mountain.py`](blender/generate_mountain.py)
- **Scène éditable Blender :** [`blender/mountain.blend`](blender/mountain.blend)
- **Map exportée pour le jeu :** [`assets/mountain.glb`](assets/mountain.glb)
