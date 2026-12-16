# Spécifications générales pour le développement de multiplayer-frontend

Ce document fournit les instructions pour le développement de multiplayer-frontend. Il décrit les conventions de codage, les dépendances et les spécifications techniques nécessaires pour assurer la compatibilité et la cohérence entre les différents modules de l'application.

## Objectif de multiplayer-frontend

Le but de multiplayer-frontend est de fournir une interface utilisateur pour les joueurs qui permettent de jouer à des jeux en ligne avec d'autres joueurs. Il doit être facile à utiliser et à comprendre pour les joueurs de tous les niveaux de compétence.

Plus précisément, il s'agit d'une interface, accessible via un navigateur web, vers un serveur de la bibliothèque [multiplayer](https://github.com/devfred78/multiplayer). Ce serveur est responsable de la gestion des connexions, des communications et des données des joueurs. Il peut être lancé sur la même machine que multiplayer-frontend, ou sur une machine différente, accessible par le réseau local ou le web.

## Spécifications de codage

### Conventions sur les commentaires et les docstrings

- Tous les commentaires doivent être écrits en anglais.
- Les modules, les classes et les fonctions doivent faire l'objet de docstrings en anglais et suivre la convention PEP 257 et le style de Google.

### Conventions de nommage

- Les noms de variables, des fonctions et des méthodes doivent être descriptifs (en anglais) et utiliser la convention snake_case.
- Les noms des classes doivent être en CamelCase.
- Les noms des constantes doivent être en MAJUSCULES.
- Les noms des modules doivent être en snake_case.
- Les noms des méthodes privées doivent être précédés d'un underscore (_).
- Les variables de classes privées doivent être précédées de deux underscores (__).
- Les variables doivent être déclarées en premier dans chaque bloc de code.

### Conventions sur les exceptions
- Limiter le nombre de classes d'exceptions personnalisées à un minimum.
- Regrouper les erreurs liées dans un module séparé pour faciliter la maintenance.
- Nommer les exceptions en anglais et utiliser la convention PascalCase avec le suffix "Error".
- Hériter de la classe Exception (ou d'une sous-classe appropriée) du module builtins. Ne pas dériver directement de BaseException.
- Chaîner les exceptions avec `raise ... from ...` pour conserver la cause d'origine.
- Structurer le code avec `try/except/else/finally` pour une gestion efficace des erreurs et de la ressource, dans la mesure du possible selon le schéma suivant:

```
try:
    # Code susceptible de générer des exceptions
except SpecificError as e:
    # traitement ciblé
except Exception as e:
    # fallback générique (évite de masquer toutes les erreurs)
else:
    # Code à exécuter si aucune exception n'est levée
finally:
    # Code à exécuter indépendamment de la présence d'exceptions (nettoyage de fichiers, connexions,...)
```

- Les messages d'erreur doivent être exclusivement en anglais.
- Les messages d'erreur doivent être explicites et, si pertinent, doivent également fournir les valeurs d'entrée qui ont causé l'erreur.
- Les exceptions doivent être enregistrées avec le module logging: logging.exception("Message").
- Dans la docstring, les exceptions doivent être mentionnées (`:raises:` ou `Raises:`). Il faut y décrire les conditions qui les déclenchent.
- L'utilisation de `assert` doit être réservée aux vérifications d'invariants internes, pas à la validation des entrées utilisateur.
- Ne pas utiliser les exceptions pour le contrôle du flux normal (exemple: sortir d'une boucle), car le mécanisme d'exception est plus coûteux que les structures de contrôle classiques.

### Autres conventions

- Toutes les propriétés de type "ID" (identifiants) doivent être des chaînes de caractères alphanumériques et doivent être générées de manière unique à l'instantiation, en utilisant la fonction `uuid.uuid4()` du module uuid. Elles doivent être en lecture seule.
- Tous les objets codés doivent faire l'objet d'un ensemble de tests unitaires pour garantir leur bon fonctionnement. Ces tests doivent couvrir tous les cas possibles d'utilisation des objets et doivent être automatisés. Ils doivent pouvoir être lancés avec `pytest`.
- Le fichier `pyproject.toml` doit être conforme à la spécification du format TOML et aux instructions décrites [ici](https://packaging.python.org/en/latest/guides/writing-pyproject-toml/) et doit contenir les informations nécessaires pour la gestion du projet avec `uv`.
- Les fichiers de documentation doivent être écrits en Markdown et doivent être mis à jour régulièrement avec les modifications apportées au code.

### Organisation du code

De manière générale, les fichiers de code doivent être structurés de manière à faciliter la compréhension et la maintenance du code. Les fichiers doivent être divisés en sections logiques et chaque section doit être bien documentée.

Sauf exception spécifiquement indiquée, les objets à implémenter (fonctions, classes, etc.) sont décrits selon l'effet attendu du point de vue de l'utilisateur de cet objet. Le développeur est libre d'ajouter tous les objets ou fichiers intermédiaires qu'il estime nécessaire pour réaliser cet effet final.

Les fichiers sont organisés selon le format d'un projet Python géré par `uv`, qui reprend la structure de projet standard Python (avec le fichier `pyproject.toml`), en y ajoutant quelques spécificités (telles que le fichier `uv.lock`).

Ainsi, les fichiers sources sont dans le répertoire `src/multiplayer_frontend`, les tests unitaires dans `tests/`, les fichiers de distribution dans `dist/`, et quelques scripts de tests plus complexes dans `scripts/`. `pyproject.toml`, `uv.lock`, `README.md`, ainsi que tous les autres fichiers de documentation et de configuration sont, eux, à la racine du projet.

Les images se situent dans le répertoire `images/`. Les avatars des joueurs sont dans le sous-répertoire `avatars/`, tandis que les illustrations des groupes se trouvent dans le sous-répertoire `illustrations/`.

### Organisation des avatars

Le répertoire `avatars` contient le fichier `manifest.json`, le fichier `avatar_default.svg`, ainsi que les répertoires `masters`, `backgrounds`, `characters` et `users`.

#### Répertoire `users`

Ce répertoire contient les images personnelles téléversées par les utilisateurs. Chaque compte dispose d'un sous-répertoire dont le nom est l'UUID qui lui est associé ; le frontend attribue cet UUID au compte lors du premier téléversement et le conserve dans `frontend-data.json`, le protocole du serveur n'exposant pas d'identifiant pour les comptes. Le fichier est nommé `avatar.jpg` ou `avatar.png` selon son format réel. La valeur enregistrée dans `frontend-data.json` est `users/<UUID>/avatar.jpg` (ou `.png`).

Une image acceptée est au format JPEG ou PNG, carrée ou non, et ne dépasse pas la taille maximale fixée par l'administrateur dans les paramètres du frontend (10 Mo par défaut, réglage local au profil du serveur utilisé, enregistré dans son `frontend-server.json`). Juste après le téléversement, une fenêtre de recadrage s'ouvre : elle présente l'image d'origine avec un cadre carré déplaçable et redimensionnable (le cadre reste carré). L'image avatar n'est générée qu'au moment de la validation, afin de ne pas ralentir les déplacements du cadre. Les boutons `Valider` et `Annuler` terminent l'opération. L'image d'origine, temporairement écrite dans le système de fichiers du frontend, est supprimée dans tous les cas à la fin de l'opération ; seule l'image recadrée est conservée comme avatar. Le téléversement d'une nouvelle image supprime la précédente, y compris lorsqu'elle utilisait une autre extension. Le choix d'un avatar du catalogue, comme la suppression du compte, supprime également l'image téléversée devenue inutile.

#### Fichier `avatar_default.svg`

Ce fichier vectoriel SVG représente une illustration d'avatar neutre composée d'une silhouette de personnage gris foncé sur un fond épuré de brume et de skyline urbaine. Il remplit trois rôles essentiels dans le frontend :
1. **Joueur temporaire / supplémentaire :** Représenter un joueur supplémentaire créé temporairement par un client (par exemple lorsqu'un même client héberge plusieurs joueurs).
2. **Avatar par défaut :** Être utilisé par défaut si l'utilisateur n'a pas choisi d'avatar.
3. **Mécanisme de secours (*fallback*) :** Servir d'illustration de secours si le frontend rencontre un problème au chargement de l'avatar (catalogue indisponible, ressource manquante ou échec de chargement).

#### Rendu de l'avatar et distinction administrateur

Lors du rendu de l'image de l'avatar d'un utilisateur, si celui-ci est administrateur du serveur, le texte "ADMIN" apparaît en surimpression au bas de l'image en blanc sur fond rouge, de telle sorte qu'il puisse être reconnu même sur la variante à 32 pixels.

#### Répertoire `masters`

Ce répertoire contient l'ensemble des fichiers de référence des avatars et arrière-plans qui seront déclinés en différentes résolutions dans les autres répertoires. Chacun des fichiers est un fichier PNG au format carré, avec une taille supérieure ou égale à 1024 pixels de côté.

Le nom des fichiers des avatars obéit à la convention suivante : `avatar_<nom_de_l_archetype>_<référence>_<genre>_<race>_<spécificité_optionnelle>.png`. Par exemple, `avatar_warrior_001_M_elfe.png`.

- Nom de l'archétype: il s'agit du type de l'avatar (par exemple son métier ou sa fonction). Le format est libre, sachant qu'il est tout-à-fait possible, et même conseillé, d'avoir plusieurs avatars avec le même archétype. Obligatoire.
- Référence: il s'agit d'un numéro qui permet d'identifier un avatar dans un archétype donné. Il est composé de trois chiffres. Obligatoire.
- Genre: il s'agit du genre de l'avatar. Les valeurs possibles sont: `M` pour masculin, `F` pour féminin, `NA` pour non applicable ou non précisé. Obligatoire.
- Race: il s'agit de la race de l'avatar au sens large, c'est-à-dire incluant possiblement l'origine éthnique (par exemple humain, elfe, nain, etc., mais également occidental, asiatique, africain, etc.). Le format est libre, avec la possibilité de mettre `NA` pour non applicable ou non précisé. Obligatoire.
- Spécificité optionnelle: il s'agit d'une précision relative à une caractéristique spécifique de l'avatar au sein de l'archétype. Le format est libre. Elle est facultative.

Le nom des fichiers des arrière-plans obéit à la convention suivante : `background_<nom_de_l_archetype>_<référence>_<spécificité_optionnelle>.png`. Par exemple, `background_blue_002_sea.png`.

- Nom de l'archétype: il s'agit du type de l'arrière-plan (par exemple sa couleur principale). Le format est libre, sachant qu'il est tout-à-fait possible, et même conseillé, d'avoir plusieurs arrière-plans avec le même archétype. Obligatoire.
- Référence: il s'agit d'un numéro qui permet d'identifier un arrière-plan dans un archétype donné. Il est composé de trois chiffres. Obligatoire.
- Spécificité optionnelle: il s'agit d'une précision relative à une caractéristique spécifique de l'arrière-plan au sein de l'archétype. Le format est libre. Elle est facultative.

#### Répertoire `characters`

Ce repertoire contient un ensemble de sous-répertoires dont les noms correspondent aux archétypes des personnages qu'ils contiennent (par exemple: `warrior`, `mage`, `archer`, etc.).
Dans chacun de ces sous-répertoires d'archétypes, se trouvent des sous-répertoires dont les noms correspondent au numéro de référence de l'avatar (par exemple: `001`, `002`, `003`, etc.).
Dans chacun de ces sous-répertoires de références, se trouvent les fichiers au format WEBP: `32.webp`, `64.webp`, `128.webp`, `256.webp`, `512.webp`, `1024.webp`. Chaque nom représente la taille de l'image (carrée) en pixels. Il s'agit des déclinaisons de l'avatar avec différentes résolutions, toutes issues du master au format PNG stocké dans le répertoire `masters` décrit dans le chapitre précédent. Ces déclinaisons servent à afficher l'avatar dans la résolution optimale selon le contexte et l'application web cliente.

#### Répertoire `backgrounds`

Ce repertoire contient un ensemble de sous-répertoires dont les noms correspondent aux archétypes des fonds d'écran qu'ils contiennent (par exemple: `forest`, `desert`, `city`, etc.).
Dans chacun de ces sous-répertoires d'archétypes, se trouvent des sous-répertoires dont les noms correspondent au numéro de référence du fond d'écran (par exemple: `001`, `002`, `003`, etc.).
Dans chacun de ces sous-répertoires de références, se trouvent les fichiers au format WEBP: `32.webp`, `64.webp`, `128.webp`, `256.webp`, `512.webp`, `1024.webp`. Chaque nom représente la taille de l'image (carrée) en pixels. Il s'agit des déclinaisons du fond d'écran avec différentes résolutions, toutes issues du master au format PNG stocké dans le répertoire `masters` décrit dans le chapitre précédent. Ces déclinaisons servent à afficher le fond d'écran dans la résolution optimale selon le contexte et l'application web cliente.

#### Fichier `manifest.json`

Ce fichier contient une liste de tous les fichiers et répertoires présents dans les répertoires `characters` et `backgrounds`. Il est utilisé pour permettre à l'application web cliente de charger les fichiers nécessaires en fonction des besoins. Il obéit au format suivant:

````json
{
  "version": 1,
  "characters_archetypes": [
    {
      "id_name": "<nom unique de l'archétype qui est affecté aux personnages concernés>",
      "default_display_name": "<nom de l'archétype qui est affiché à l'écran, dans la langue par défaut>"
    },
    {
      ... (mêmes éléments pour les archétypes de personnage suivants)
    },
    ... (pour chaque archétype de personnage)
  ],
  "backgrounds_archetypes": [
    {
      "id_name": "<nom unique de l'archétype qui est affecté aux arrière-plans concernés>",
      "default_display_name": "<nom de l'archétype qui est affiché à l'écran, dans la langue par défaut>"
    },
    {
      ... mêmes éléments pour les archétypes d'arrière-plan suivants)
    },
    ... (pour chaque archétype d'arrière-plan)
  ],
  "characters": [
    {
      "archetype_id": "<ID de l'archétype affecté au personnage>",
      "reference": "<référence du personnage en 3 chiffres>",
      "gender": "<genre du personnage (M, F, ou NA)>",
      "race": "<race du personnage, dans la langue par défaut>",
      "specificities": "<spécificités du personnage, dans la langue par défaut (la chaine de caractères peut être vide)>",
      "master_file": "<fichier master du personnage>",
      "variants": [
        "32": {
          "file": "<nom du fichier correspondant à cette variante (par exemple: 32.webp)>",
          "width": <largeur en pixels de cette variante (par exemple: 32)>,
          "height": <hauteur en pixels de cette variante (par exemple: 32)>
        },
        "64": {
          ... (mêmes éléments pour les variantes suivantes)
        },
        ... (lorsque les variantes existent: "128", "256", ...)
      ]
    },
    {
      ... (mêmes éléments pour les personnages suivants)
    },
    ... (pour chaque personnage)
  ],
  "backgrounds": [
    {
      "archetype_id": "<ID de l'archétype affecté à l'arrière-plan>",
      "reference": "<référence de l'arrière-plan en 3 chiffres>",
      "specificities": "<spécificités de l'arrière-plan, dans la langue par défaut (la chaine de caractères peut être vide)>",
      "master_file": "<fichier master de l'arrière-plan>",
      "variants": [
        "32": {
          "file": "<nom du fichier correspondant à cette variante (par exemple: 32.webp)>",
          "width": <largeur en pixels de cette variante (par exemple: 32)>,
          "height": <hauteur en pixels de cette variante (par exemple: 32)>
        },
        "64": {
          ... (mêmes éléments pour les variantes suivantes)
        },
        ... (lorsque les variantes existent: "128", "256", ...)
      ]
    },
    {
      ... (mêmes éléments pour les arrière-plans suivants)
    },
    ... (pour chaque arrière-plan)
  ]
}
````

Le fichier `manifest.json` regroupe l'ensemble des informations permettant de produire et d'affecter un avatar à un utilisateur. Les noms dans la langue par défaut sont en anglais, et sont utilisés s'il n'existe pas de traduction dans les fichiers de langue du frontend.


## Spécifications d'implémentation

La communication entre multiplayer-frontend et le serveur multiplayer utilise le [protocole défini dans la documentation de la bibliothèque multiplayer](https://github.com/devfred78/multiplayer/blob/main/PROTOCOLE.md). Ce protocole est implémenté dans les objets du module `client` de la bibliothèque multiplayer, notamment dans la classe `GameClient`. L'usage de ce module est donc requis pour la réalisation de multiplayer-frontend.

Les caractéristiques du frontend sont sauvegardées dans trois sortes de fichiers JSON : `frontend-server.json` contient la connexion au serveur multiplayer et les réglages du serveur (langue, nom du site, icône du site, taille maximale des avatars), `frontend-settings.json` contient l'ensemble des langues disponibles (et l'index des profils de serveur, voir « Profils de serveur ») et `frontend-data.json` contient les comptes, les groupes et les parties. La connexion, les réglages et les données appartiennent à un profil de serveur, tandis que l'ensemble des langues disponibles est commun à tous les profils. Chaque fichier est lu au démarrage du frontend (ou est créé s'il n'existe pas), et est mis à jour à chaque fois que les caractéristiques qu'il contient sont modifiées. Un ancien fichier unique `frontend.json` est converti automatiquement vers ces trois fichiers puis archivé. Dans la suite du document, il est précisé quelles caractéristiques sont sauvegardées.

## Spécifications fonctionnelles

### Définitions

### Niveaux d'accès d'un client

Un client qui se connecte au serveur multiplayer (par exemple le frontend) se voit associer un niveau d'accès courant. Ce niveau détermine les requêtes que le client est autorisé à utiliser.
Chaque client commence avec le niveau d’accès le plus faible. Il peut ensuite obtenir un niveau supérieur en réussissant les opérations d’authentification ou d’autorisation prévues par le protocole.
Les niveaux d’accès sont hiérarchiques : un client disposant d’un niveau donné peut utiliser les requêtes de ce niveau ainsi que celles des niveaux inférieurs.
Les niveaux d’accès sont les suivants.

- "Ouvert" ou `OPEN`: Tout client dispose de ce niveau par défaut. Ce niveau permet uniquement les opérations publiques, par exemple:
     - Découvrir un serveur
     - Consulter certaines informations publiques
     - Commencer une procédure d'authentification
     - Accéder aux informations explicitement exposées sans restriction
- "Basique" ou `BASE`: Ce niveau est accordé lorsqu'un client a satisfait aux conditions générales d'accès au serveur multiplayer, par exemple la présentation du mot de passe du seveur si celui-ci est requis. Si aucun mot de passe serveur n'est configuré, ce niveau est considéré comme équivalent au niveau `OPEN`.
- "Joueur" ou `PLAYER`: Accès réservé aux joueurs authentifiés. Ce niveau permet au client d’agir en tant que joueur identifié. Il peut notamment permettre de :
     - Rejoindre une partie en tant que joueur
     - quitter une partie
     - effectuer des actions de jeu
     - accéder aux informations liées à ses propres parties
     - recevoir les notifications associées à ses parties.
- "Administrateur de groupe" ou `GROUP_ADMIN`: Accès réservé aux administrateurs de groupe. Ce niveau permet d’effectuer des opérations d’administration limitées aux groupes pour lesquels le client dispose des droits nécessaires. Ce niveau n’implique pas un accès complet à l’administration du serveur. Il peut notamment permettre de :
     - créer, modifier ou supprimer des parties dans un groupe administré
     - gérer certains paramètres de groupe
     - consulter des informations d’administration limitées au périmètre autorisé.
- "Administrateur de serveur" ou `ADMIN`: Accès administrateur serveur. Ce niveau donne accès aux opérations d’administration globale du serveur. Il peut notamment permettre de :
     - gérer les utilisateurs
     - gérer tous les groupes et toutes les parties
     - modifier la configuration serveur
     - déclencher une sauvegarde ou un rechargement persistant
     - consulter des informations globales d’état
     - arrêter proprement le serveur.

#### Rôle d'un utilisateur

Le rôle d'un utilisateur est une caractéristique qui définit les droits et les permissions de l'utilisateur authentifié sur le serveur multiplayer. Il peut être utilisé pour contrôler l'accès aux fonctionnalités du serveur multiplayer, ou pour personnaliser l'interface utilisateur en fonction du rôle de l'utilisateur.

Un utilisateur multiplayer peut avoir les rôles suivants:
- "Joueur" ou `PLAYER`: un joueur standard qui peut rejoindre et participer à des parties
- "Administrateur de groupe" ou `GROUP_ADMIN`: un joueur qui peut gérer les parties au sein des groupes qui lui sont assignés. Ce rôle inclut les permissions de "Joueur".
- "Administrateur de serveur" ou `ADMIN`: un utilisateur qui a un accès administratif complet au serveur. Ce rôle englobe le rôle d' "administrateur de groupe".

Ces rôles correspondent aux niveaux d'accès du client qui nécessitent une authentification. Ainsi, le niveau d'accès du client dépend du rôle de l'utilisateur connecté.

### Langues

L'interface utilisateur est disponible dans les langues suivantes:
- Anglais
- Français

L'ensemble des langues disponibles est sauvegardé dans le fichier `frontend-settings.json`, commun à tous les profils.

Les textes de l'interface utilisateur sont sauvegardés, pour chaque langue, dans un fichier JSON dont le nom est au format `frontend_<langue>.lng`.

La langue par défaut est l'anglais. Une fois connecté, l'utilisateur peut choisir sa langue. Celle-ci est sauvegardée dans le fichier `frontend-server.json` du profil du serveur utilisé. À la prochaine connexion, l'interface utilisateur sera affichée automatiquement dans la langue choisie.

### Interface utilisateur

La fenêtre est découpée en 4 zones :
- La zone d'information serveur, située en haut à gauche de la fenêtre, sous la forme d'une zone rectangulaire escamotable;
- La zone de menu, située à gauche de la fenêtre, sous la forme d'une barre latérale de taille fixe:
- La zone de connexion, située en haut à droite de la fenêtre, sous la forme d'une zone rectangulaire escamotable;
- La zone principale, qui correspond au reste de la fenêtre.

#### Zone d'information serveur

La zone d'information serveur présente les caractéristiques du serveur multiplayer auquel le frontend est connecté. Si le frontend n'est pas connecté à un serveur, cette zone est masquée.
Les caractéristiques affichées sont:
- Nom du serveur
- Adresse IP du serveur (`ADMIN` uniquement)
- Un bouton `Sauvegarder` pour demander une sauvegarde immédiate de la persistance au serveur (`ADMIN` uniquement)
- Un bouton `Déconnecter` pour déconnecter le frontend du serveur (`ADMIN` uniquement)
- Un bouton `Redémarrer` pour redémarrer le serveur (`ADMIN` uniquement)
- Nombre d'utilisateurs connectés au serveur
- Un bouton `Changer de serveur` pour quitter le serveur et en choisir un autre (tous niveaux d'accès)

> Les boutons `Déconnecter`, `Redémarrer` et `Changer de serveur` ouvrent une fenêtre de confirmation avant de réaliser l'action. La confirmation de `Changer de serveur` indique combien d'autres fenêtres utilisent le frontend, puisqu'elles partagent toutes sa connexion unique et passent elles aussi au nouveau serveur.

#### Zone de menu

Les choix disponibles dans la zone de menu dépendent du rôle de l'utilisateur connecté. En fonction de ces choix, le mode de la zone principale sera modifié. Les choix du menu sont:
- Accueil
- Gestion des utilisateurs (`ADMIN` uniquement)
- Modèle de création de joueur (`ADMIN` uniquement, lorsque le serveur propose les modèles de création de joueur, c'est-à-dire la fonctionnalité `player_factory` de la révision 2.1 du protocole)
- Modèle de création de partie (`ADMIN` uniquement, lorsque le serveur propose les modèles de création de partie, c'est-à-dire la fonctionnalité `game_factory` de la révision 2.1 du protocole)
- Réglages serveur (`ADMIN` uniquement)

#### Zone de connexion

La zone de connexion se présente comme une petite zone d'une ligne de hauteur, et de largeur dépendante de ce qui y est affiché.

Avant connexion, il y est affiché simplement "non connecté" (ou l'équivalent dans la langue choisie).

Après connexion, il y est affiché le nom d'utilisateur connecté, ainsi qu'une petite image représentant l'avatar de l'utilisateur.

Lorsque l'utilisateur passe la souris sur cette zone, alors celle-ci s'agrandit vers le bas, pour afficher les éléments suivants:
- Si l'utilisateur n'est pas connecté:
     - Un champ de saisie de nom d'utilisateur
     - Un champ de saisie de mot de passe
     - Un bouton de connexion
     - Un bouton de création de compte (si la configuration du serveur le permet)

> Un clic sur le bouton de création de compte ouvre une fenêtre avec les champs de saisie suivants:
> - Nom d'utilisateur
> - Mot de passe
> - Confirmation du mot de passe
> - e-mail (optionnel)
> - Une liste déroulante permettant de choisir la langue de l'utilisateur. Chaque élément de cette liste est présenté par un petit drapeau, suivi du nom de la langue dans la langue actuelle de l'utilisateur. Par exemple, pour l'anglais, le drapeau sera celui de l'Angleterre, et le nom de la langue sera "English" si l'utilisateur est actuellement configuré en anglais, ou "Anglais" s'il est en français.
> - Un bouton "Avatar" permettant de choisir l'avatar de l'utilisateur. À l'appui sur ce bouton, une zone rectangulaire s'affiche en surbrillance, avec 2 sous-zones, permettant à l'utilisateur de choisir l'arrière-plan d'une part, et le personnage d'autre part, au travers d'un ensemble de miniatures. Il y a également une zone d'aperçu permettant de visualiser le résultat arrière-plan + personnage, dans un format plus grand que les miniatures des 2 zones de choix, chaque fois que l'utilisateur choisi, par un clic sur la miniature, un arrière-plan ou un personnage. Ce choix est sauvegardé dans le fichier `frontend-data.json`

- Si l'utilisateur est connecté:
     - Le nom de l'utilisateur
     - L'avatar de l'utilisateur (image de 64 pixels par défaut)
     - Le rôle de l'utilisateur
     - Sa langue actuellement définie
     - Un bouton de modification de profil
     - Un bouton de déconnexion

> Un clic sur le bouton de modification de profil ouvre une fenêtre avec les champs de saisie suivants:
> - Mot de passe
> - Confirmation du mot de passe
> - e-mail (optionnel)
> - Une liste déroulante permettant de choisir la langue de l'utilisateur. 
> - Un bouton "Avatar" permettant de choisir l'avatar de l'utilisateur, soit parmi les arrière-plans et personnages du catalogue, soit en téléversant une image personnelle carrée au format JPEG ou PNG, puis en recadrant la zone à conserver dans la fenêtre qui s'ouvre aussitôt après le téléversement.
> - Un bouton "Enregistrer les modifications", qui permet de sauvegarder les modifications apportées aux champs de saisie:
>     - Le nouveau mot de passe est transmis au serveur multiplayer
>     - Le nouvel e-mail est transmis au serveur multiplayer
>     - La nouvelle langue est sauvegardée dans le fichier `frontend-server.json` du profil utilisé
>     - Le nouvel avatar est sauvegardé dans le fichier `frontend-data.json` ; lorsqu'une image a été téléversée, celle-ci est écrite dans `images/avatars/users/<UUID>/` et remplace l'image précédente.

#### Zone principale en mode "Accueil"

L'organisation de la zone principale dépend du niveau d'accès du client, ainsi que du rôle de l'utilisateur authentifié. À cela se rajoute un état particulier: celui où le frontend n'est pas connecté au serveur multiplayer, ce qui est le cas notamment lors du premier lancement du frontend.

##### Elements communs à tous les niveaux d'accès

###### Groupes

Les groupes sont représentés sous forme d'un carré de couleur bleue, avec:
- En haut du carré au centre, le nom du groupe.
- En haut du carré à gauche, un cadenas si le groupe est protégé par un mot de passe.
- En haut du carré à droite, un pictogramme de modèle si le groupe a été créé avec un modèle de création de partie (champ `has_game_factory` de la liste des groupes).
- En bas du carré, le nombre de parties dans le groupe.
- Au centre du carré, une illustration représentant le groupe (image de 64 pixels par défaut).

Un clic sur un groupe ouvre directement une zone en-dessous où le groupe est présenté et où sont affichées ses parties. Si le groupe est protégé par un mot de passe qui n'a pas encore été accepté lors de cette session, une fenêtre demande d'abord ce mot de passe.

La zone ouverte contient, de haut en bas:
- L'illustration du groupe, son nom et la liste de ses administrateurs (avatar et nom). Les administrateurs sont montrés à tous les clients, y compris au niveau `BASE`, car tout client peut lire la liste des comptes et des groupes qu'ils administrent.
- Les actions disponibles sur le groupe: un bouton `Créer une partie` (si la configuration du serveur autorise le client à créer des parties), qui ouvre la fenêtre de création de partie avec le groupe déjà choisi et figé; et, lorsque le client est administrateur du groupe (niveau d'accès `GROUP_ADMIN` et groupe assigné à son compte) ou administrateur du serveur (`ADMIN`), un bouton `Modifier le groupe`, ainsi qu'un bouton `Supprimer le groupe` pour les administrateurs du serveur.
- Le tableau des parties du groupe, précédé de trois cases à cocher de filtrage: `Créées par moi`, `Je suis joueur` et `J'observe`. Sans filtre coché, toutes les parties visibles sont listées; sinon une partie est listée lorsqu'elle correspond à au moins un filtre coché. Les filtres sont conservés pour chaque groupe lors du redessin de la page ou après une nouvelle connexion. Lorsqu'aucune partie ne correspond, un message l'indique.

Le tableau comporte une ligne par partie, colorée selon l'état de la partie (voir « Parties » pour les couleurs), et les colonnes `Partie` (illustration et nom, suivis d'un cadenas lorsque la partie est protégée par un mot de passe et d'une icône de pause lorsqu'elle est en pause), `Créateur` (nom d'utilisateur du créateur, lorsqu'il est connu), `Joueurs` (nombre minimum requis, nombre actuel et nombre maximum, par exemple « 2 > 3 > 5 »; « ∞ » lorsqu'il n'y a pas de maximum), et `Observateurs` (nombres actuel et maximum). Un clic sur une ligne ouvre juste en dessous le détail de la partie (voir « Parties »).

Le bouton `Modifier le groupe` ouvre une fenêtre permettant de gérer le groupe:
     - Nom du groupe
     - Mot de passe du groupe
     - Illustration du groupe
     - Modèle de création de partie (proposé lorsque le serveur offre la fonctionnalité `game_factory`): voir ci-dessous
     - Bannir un utilisateur du groupe
     - Supprimer le bannissement d'un utilisateur pour le groupe
     - Supprimer le groupe (uniquement si `ADMIN`)

> Dans la fenêtre `Modifier le groupe`, le modèle de création de partie se présente comme une liste déroulante des modèles de création de partie du serveur, présentés par leur nom, complétée du choix "Aucun" (qui retire le modèle du groupe). La liste est pré-sélectionnée sur le modèle actuel du groupe, que le serveur indique dans la liste des groupes (champ `game_factory_template_id` de la réponse `GROUP_LIST_RESPONSE`), ou sur "Aucun" si le groupe n'a pas de modèle. Lorsque le groupe est doté d'une factory de parties mais que son modèle n'est plus disponible (modèle supprimé depuis la création du groupe, ou identifiant non fourni par le serveur), la liste est pré-sélectionnée sur un choix "Modèle actuel (inchangé)", le groupe conservant sa copie des options de ce modèle. Le modèle actuel peut avoir été modifié depuis son affectation au groupe ; le groupe n'en conserve pas moins les options qu'il avait lors de cette affectation, et le choix de ce même modèle dans la liste n'est donc pas transmis au serveur s'il n'a pas été changé. Ce champ n'est modifiable que tant que le groupe ne compte aucune partie : dans le cas contraire, il est désactivé et un message en indique la raison. Le choix d'un autre modèle remplace la factory de parties du groupe par une factory construite à partir d'une copie des options de ce modèle (requête `GROUP_FACTORY_SET`) ; le choix "Aucun" la retire. Les utilisateurs qui préparent alors une partie dans ce groupe voient leur formulaire de création mis à jour. Si le serveur refuse la modification (par exemple parce qu'une partie vient d'être créée dans le groupe, code `GROUP_HAS_GAMES`), son message d'erreur est affiché et le modèle du groupe reste inchangé.

###### Parties

Les parties sont listées dans un tableau, soit dans un groupe ouvert (voir « Groupes »), soit dans la zone « Parties sans groupe ». Chaque ligne est colorée selon l'état de la partie et présente l'illustration et le nom de la partie (suivis d'un cadenas si elle est protégée par un mot de passe et d'une icône de pause si elle est en pause), son créateur, ses nombres de joueurs et d'observateurs.

La couleur d'une ligne dépend de l'état de la partie:
- Vert: la partie est en attente de joueurs
- Jaune: la partie est en cours de jeu, et des observateurs peuvent encore la rejoindre
- Orange: la partie est en cours de jeu, et aucun observateur ne peut rejoindre la partie
- Rouge: la partie est terminée, mais les joueurs peuvent toujours voir la partie

La zone « Parties sans groupe » est repliable: son titre est suivi d'un bouton fléché, et un clic sur le titre ou sur le bouton déplie ou replie la liste des parties orphelines, présentées dans le même tableau. La zone est repliée par défaut.

> Les parties terminées sont masquées par défaut. Tout utilisateur authentifié peut les afficher avec l'interrupteur « Afficher les parties terminées » en haut de la fenêtre, et le choix est mémorisé pour son compte. Un utilisateur connecté au niveau BASE n'a pas d'interrupteur, et les parties terminées ne sont jamais affichées.

Un clic sur une ligne d'un tableau de parties ouvre en dessous une zone composée de trois parties: un en-tête avec l'illustration de la partie (assombrie et surmontée d'une icône de pause lorsque la partie est en pause), son nom (suivi d'un cadenas doré lorsque la partie est protégée par un mot de passe), son état, les nombres de joueurs et d'observateurs, et le nombre minimum de joueurs requis pour démarrer la partie lorsqu'il y en a un; la liste des joueurs et des observateurs, chacun affiché sur un fond clair avec son avatar, son nom et son rôle; et les actions possibles selon les autorisations accordées sur le serveur au niveau BASE, et selon l'état de la partie:
- `Jouer`: rejoindre la partie en tant que joueur
- `Observer`: rejoindre la partie en tant qu'observateur
- `Gérer`: afficher les options de gestion de la partie. Ce bouton n'est affiché que si l'utilisateur est le créateur de la partie, ou si l'utilisateur est un administrateur du groupe de la partie ou du serveur.
- `Supprimer la partie`: supprimer définitivement une partie terminée ou une partie qui n'a pas encore commencé. Ce bouton n'est affiché que pour une partie terminée lorsque la suppression des parties terminées est autorisée, et pour une partie en attente lorsque la suppression des parties en attente est autorisée ; dans les deux cas, l'utilisateur doit faire partie des acteurs autorisés par le choix exclusif correspondant des paramètres du serveur (administrateur du serveur, administrateur du groupe de la partie, créateur de la partie). Il s'accompagne d'une confirmation et n'est pas disponible si le serveur n'a pas activé la suppression. Le bouton `Gérer` d'une partie terminée reste affiché mais désactivé.

> Un utilisateur peut participer à plusieurs parties simultanément, en tant que joueur comme en tant qu'observateur. Un même objet `Player` du serveur ne pouvant participer qu'à une seule partie, le frontend utilise un objet `Player` distinct pour chaque participation : il réutilise un objet `Player` de l'utilisateur qui ne participe à aucune partie (par exemple après avoir quitté une partie), et en crée un nouveau, au nom de l'utilisateur, lorsqu'il n'y en a aucun. Lorsque l'utilisateur est authentifié, chacun de ces objets est rattaché à son compte au travers de l'attribut `players_id`, ce qui permet de retrouver ses participations lors des connexions suivantes.

> Les joueurs et les observateurs d'une partie sont visibles par tous lorsque le réglage du serveur le permettant est activé (voir le mode "Réglages du serveur"). Dans le cas contraire, seuls les administrateurs du serveur, les administrateurs du groupe de la partie (qui se comportent comme des administrateurs restreints aux parties de leurs groupes) et le créateur de la partie peuvent les voir ; les autres utilisateurs voient un message indiquant que cette liste ne leur est pas accessible. Le bouton `Bannir` placé à côté d'un participant n'est affiché qu'à un utilisateur autorisé à gérer la partie.

> Dans la liste des joueurs d'une partie créée avec un modèle de création de joueur, chaque joueur affiche les valeurs qu'il a choisies pour les deux premières options visibles du formulaire qui ne correspondent pas à son nom, à côté de son nom ; les options cachées ne sont jamais affichées.

> Lorsque la partie a été créée avec un modèle de création de joueur, la zone ouverte sous la partie l'indique, et le bouton `Jouer` ouvre d'abord un formulaire de création de joueur construit à partir des options du modèle : une case à cocher, un nombre, une liste de choix ou un champ de texte par option, pré-rempli avec la valeur proposée par le serveur. Les options marquées comme cachées sont absentes du formulaire, et le serveur leur attribue leur valeur proposée. Pour une option à valeur unique, les valeurs déjà prises par les autres joueurs de la partie sont retirées des listes de choix et refusées par les autres champs ; le formulaire est mis à jour en direct lorsque d'autres joueurs rejoignent ou quittent la partie (notification `GAME_FACTORY_UPDATED`), et l'utilisateur est averti lorsqu'une valeur qu'il avait choisie vient d'être prise. La validation du formulaire crée un nouvel objet `Player` portant les valeurs choisies et le fait rejoindre la partie en une seule opération (requête `GAME_FACTORY_JOIN`). Le serveur réservant ce formulaire aux utilisateurs authentifiés, le bouton `Jouer` d'une telle partie n'est pas proposé au niveau `BASE`.

> Les boutons `Jouer` et `Observer` renvoient vers un module qui gère la partie, dépendante du type de jeu.
> Ces modules n'étant pas encore implémentés, cette version du frontend se limite à
> afficher une fenêtre où il est inscrit "Ajout simulé d'un joueur" ou "Ajout simulé d'un observateur", sans aucun autre effet à ce stade.
> L'implémentation de modules est prévu dans la suite du développement du frontend.

> Le bouton `Gérer` ouvre une fenêtre qui permet de gérer la partie. Les options suivantes sont disponibles:
> - Démarrer la partie: possible uniquement lorsque la partie réunit le nombre minimum de joueurs fixé à sa création. Tant que ce n'est pas le cas, le bouton est désactivé et un message indique le nombre de joueurs requis et le nombre actuel.
> - Bannir un observateur de la partie
> - Bannir un joueur de la partie: selon le type de jeu, la partie peut continuer à se dérouler sans incidence, ou s'interrompre, ou encore se terminer sur la victoire d'un autre joueur (par exemple dans le cas d'un jeu à 2 joueurs). Le comportement du jeu suite au bannissement d'un joueur est gérée au niveau du serveur multiplayer.
> - Arrêter la partie en cours: la partie est définitivement arrêtée.
> - Mettre en pause la partie en cours: la partie est interrompue momentanément.
> - Reprendre la partie en cours: la partie est reprise après une interruption.

###### Création d'une partie dans un groupe doté d'un modèle de création de partie

Lorsque le groupe choisi dans la fenêtre de création d'une partie (bouton `Nouvelle partie`, ou bouton `Créer une partie` d'un groupe ouvert) a été créé avec un modèle de création de partie, c'est-à-dire qu'il est doté d'une factory de parties (objet `GameFactory` de la bibliothèque `multiplayer`), le formulaire de création s'adapte aux options de cette factory, que le frontend récupère auprès du serveur (requête `GROUP_FACTORY_GET`) dès que le groupe est sélectionné :
- Le formulaire indique le nom du modèle de création de partie du groupe, retrouvé à partir de l'identifiant fourni par le serveur (champ `template_id` de la réponse `GROUP_FACTORY_GET_RESPONSE`). Lorsque ce modèle n'est plus disponible, le formulaire indique simplement que le groupe utilise un modèle de création de partie.
- Chaque option visible de la factory est présentée par un champ construit selon son type (case à cocher, nombre, liste de choix ou champ de texte), accompagné de sa description et pré-rempli avec la valeur proposée par le serveur. Les options marquées comme cachées sont absentes du formulaire, et le serveur leur attribue leur valeur proposée.
- Les champs standards du formulaire (nom de la partie, mot de passe, nombre de joueurs minimum, nombre de joueurs maximum, nombre d'observateurs maximum, tour par tour, modèle de création de joueur) sont remplacés par les champs des options de la factory : lorsqu'il crée une partie à partir de la factory d'un groupe, le serveur ne retient que les valeurs de la factory, les attributs de la partie qui n'y figurent pas prenant leur valeur par défaut. Seule l'illustration de la partie, conservée par le frontend, reste proposée.
- Si le groupe est protégé par un mot de passe que le frontend ne connaît pas encore, ce mot de passe est demandé avant la lecture du formulaire ; en cas d'abandon, un bouton permet de relancer cette lecture.
- Pour une option désignant le modèle de création de joueur de la partie, les choix sont présentés sous le nom des modèles de création de joueur, et non sous leur identifiant.
- Pour une option à valeur unique, les valeurs déjà prises par les autres parties du groupe sont retirées des listes de choix et refusées par les autres champs ; le formulaire est mis à jour en direct lorsque des parties sont ajoutées au groupe ou en sont retirées (notification `GAME_CREATION_FACTORY_UPDATED`), et l'utilisateur est averti lorsqu'une valeur qu'il avait choisie vient d'être prise.
- Le bouton `Créer` crée la partie et l'ajoute au groupe en une seule opération, en transmettant les valeurs présentées à l'utilisateur, y compris les valeurs proposées qu'il n'a pas modifiées (champ `game_factory_values` de la requête `GAME_CREATE`). Les valeurs sont contrôlées par le frontend avant l'envoi (valeur requise, bornes, incrément, valeur déjà prise par une autre partie du groupe), le message indiquant l'option concernée. Si le serveur refuse malgré tout la création (par exemple parce qu'une valeur vient d'être prise), son message d'erreur est affiché et le formulaire est relu, de sorte que les valeurs devenues indisponibles y apparaissent.

Lorsque le groupe choisi n'est pas doté de modèle de création de partie, ou lorsque la partie est créée sans groupe, le formulaire standard est affiché sans changement.

##### Frontend non connecté au serveur multiplayer

Les éléments suivants sont affichés:
- Les champs de saisie suivants:
     - Adresse du serveur
     - Port du serveur, avec comme valeur préremplie la valeur par défaut du serveur multiplayer
     - Mot de passe du serveur (optionnel)
- La case à cocher suivante:
     - Connexion sécurisée TLS 1.3
- Les boutons suivants:
     - Connexion
     - Rechercher un serveur sur le réseau local

Un clic sur le bouton `Connexion` tente de connecter le frontend au serveur multiplayer à partir des éléments indiqués dans les champs de saisie et de la case à cocher.
- Si la connexion réussit, le frontend est alors connecté au serveur multiplayer. Ces informations sont sauvegardées dans le fichier `frontend-server.json`, afin d'être utilisées lors du redémarrage du frontend, pour se reconnecter directement au serveur multiplayer.
- Si la connexion échoue, le frontend affiche un message d'erreur indiquant la raison de l'échec.

Un clic sur le bouton `Rechercher un serveur sur le réseau local` tente de trouver un serveur multiplayer sur le réseau local en utilisant la fonction de découverte automatique.
- Si au moins un serveur est trouvé, une fenêtre apparait avec la liste des noms des serveurs trouvés, leur adresse, leur port, le fait qu'ils soient ou pas sécurisés TLS 1.3. Un clic sur la ligne d'un serveur tente de connecter le frontend à ce serveur. Si un mot de passe est nécessaire, alors une seconde fenêtre apparait, pour demander à l'utilisateur ce mot de passe.
     - Si la connexion réussit, le frontend est alors connecté au serveur multiplayer. Ces informations sont sauvegardées dans le fichier `frontend-server.json`, afin d'être utilisées lors du redémarrage du frontend, pour se reconnecter directement au serveur multiplayer.
     - Si la connexion échoue, le frontend affiche un message d'erreur indiquant la raison de l'échec.
- Si aucun serveur n'est trouvé au bout d'1 minute, le frontend affiche un message indiquant qu'aucun serveur n'a été trouvé.

Toute connexion réussie passe le frontend au niveau `BASE`.

Sous le formulaire de connexion, la liste des serveurs déjà utilisés (voir « Profils de serveur ») est affichée, lorsqu'il y en a au moins un. Pour chaque serveur, elle indique son nom et son adresse, et propose un bouton pour l'utiliser à nouveau (le frontend se connecte avec l'adresse et le mot de passe du serveur mémorisés dans son profil, sans rien saisir), un bouton pour le renommer et, sauf pour le serveur en cours d'utilisation, un bouton pour l'oublier. Oublier un serveur demande une confirmation, puis supprime son profil et tout ce qui est stocké localement pour lui (personnalisation des comptes, groupes, parties, avatars téléversés) ; le serveur multiplayer lui-même n'est pas affecté. Dans la fenêtre qui liste les serveurs trouvés sur le réseau local, les serveurs déjà connus sont signalés.

##### Profils de serveur

Le frontend peut travailler avec plusieurs serveurs multiplayer, mais un seul à la fois : il se déconnecte d'un serveur avant de se connecter à un autre. Tout ce que le frontend stocke pour un serveur (sa connexion, la personnalisation des comptes, les groupes, les parties, les avatars téléversés) appartient à un profil, et est retrouvé lorsque le frontend se reconnecte à ce serveur, quoi qu'il se soit passé avec les autres serveurs entre-temps.

- Un serveur est reconnu grâce à son identifiant permanent (`instance_id`, annoncé avant toute authentification par les serveurs de révision 2.4 du protocole ou plus récente), et non grâce à son adresse : un serveur qui change d'adresse, de port ou de nom conserve son profil, et un serveur réinstallé sans ses données (donc avec un nouvel identifiant) reçoit un nouveau profil. Un serveur qui n'annonce aucun identifiant est reconnu grâce à son adresse.
- La première connexion à un serveur crée son profil. Le profil utilisé jusque-là (celui qui contient les données stockées par les anciennes versions du frontend) est repris par le premier serveur avec lequel il est utilisé, lorsque son adresse correspond, ou lorsqu'il n'a jamais servi.
- La langue, le nom du site, l'icône du site et la taille maximale des avatars sont des réglages du frontend lui-même, mais chaque profil a les siens : ils se personnalisent indépendamment pour chaque serveur et sont enregistrés dans son fichier `frontend-server.json`. Un nouveau profil démarre avec la langue en cours et la valeur par défaut des autres réglages. Une icône personnelle est enregistrée par profil (`site-icon-<identifiant du profil>.png`) et supprimée avec lui. Seul l'ensemble des langues disponibles est commun à tous les profils.
- Au démarrage, le frontend se reconnecte au serveur du profil utilisé en dernier.
- Le frontend n'a qu'une seule connexion au serveur multiplayer, partagée par toutes les fenêtres de navigateur : changer de serveur les concerne toutes. Les fenêtres ouvertes sur le frontend constatent le changement et se rechargent, abandonnant ce qu'elles montraient (fenêtres ouvertes, formulaires en cours de saisie) puisque cela concernait l'ancien serveur ; un message indique à l'utilisateur quel serveur est désormais utilisé.
- Le premier profil conserve les fichiers des anciennes versions ; chaque autre profil dispose d'un répertoire `profiles/<identifiant>/`, à côté du fichier `frontend-settings.json`, contenant ses propres fichiers `frontend-server.json` et `frontend-data.json`. Les avatars téléversés restent dans `images/avatars/users/`, dans un sous-répertoire portant l'UUID du compte, qui est unique.

##### Frontend au niveau d'accès `BASE`

Il s'agit du niveau d'accès au serveur sans authentification. Il permet aux utilisateurs de naviguer dans le serveur sans avoir besoin de s'authentifier. Il est accessible par défaut lorsqu'un utilisateur n'est pas connecté. À ce niveau, la zone principale du frontend est organisée comme suit:
- Le nom du serveur est affiché en haut de la page, en tant que titre.
- Un bouton `Nouvelle partie` permettant de créer une nouvelle partie (si autorisé dans la configuration du serveur).
- Une zone "Groupes du serveur" où sont affichés les groupes du serveur.
- Une zone "Parties sans groupe" où sont affichées les parties orphelines, si celles-ci sont autorisées dans la configuration du serveur.

Un clic sur le bouton `Nouvelle partie` ouvre une fenêtre où sont affichées les options pour créer une nouvelle partie:
- Choix du groupe (si le groupe choisi a été créé avec un modèle de création de partie, les champs suivants s'adaptent aux options de ce modèle : voir « Création d'une partie dans un groupe doté d'un modèle de création de partie »)
- Nom de la partie
- Mot de passe (optionnel)
- Illustration de la partie (optionnel)
- Nombre de joueurs minimum pour démarrer la partie (0 pour aucun minimum ; il ne peut pas dépasser le nombre de joueurs maximum)
- Nombre de joueurs maximum
- Nombre d'observateurs maximum
- Modèle de création de joueur (optionnel, proposé lorsque le serveur définit au moins un modèle)
- Un bouton `Créer` pour créer la partie

##### frontend au niveau d'accès `PLAYER`

Il s'agit du niveau d'accès au serveur avec authentification en tant qu'utilisateur de rôle `PLAYER`. À ce niveau, la zone principale du frontend est organisée comme suit:
- Le nom du serveur est affiché en haut de la page, en tant que titre.
- Un bouton `Nouvelle partie` permettant de créer une nouvelle partie.
- Une zone "Groupes du serveur" où sont affichés les groupes du serveur.
- Une zone "Parties sans groupe" où sont affichées les parties orphelines, si celles-ci sont autorisées dans la configuration du serveur.

Un clic sur le bouton `Nouvelle partie` ouvre une fenêtre où sont affichées les options pour créer une nouvelle partie:
- Choix du groupe (si le groupe choisi a été créé avec un modèle de création de partie, les champs suivants s'adaptent aux options de ce modèle : voir « Création d'une partie dans un groupe doté d'un modèle de création de partie »)
- Nom de la partie
- Mot de passe (optionnel)
- Illustration de la partie (optionnel)
- Nombre de joueurs minimum pour démarrer la partie (0 pour aucun minimum ; il ne peut pas dépasser le nombre de joueurs maximum)
- Nombre de joueurs maximum
- Nombre d'observateurs maximum
- Modèle de création de joueur (optionnel, proposé lorsque le serveur définit au moins un modèle)
- Un bouton `Créer` pour créer la partie

##### frontend au niveau d'accès `GROUP_ADMIN`

Il s'agit du niveau d'accès au serveur avec authentification en tant qu'utilisateur de rôle `GROUP_ADMIN`. À ce niveau, la zone principale du frontend est organisée comme suit:
- Le nom du serveur est affiché en haut de la page, en tant que titre.
- Un bouton `Nouvelle partie` permettant de créer une nouvelle partie.
- Une zone "Groupes du serveur" où sont affichés les groupes du serveur.
- Une zone "Parties sans groupe" où sont affichées les parties orphelines, si celles-ci sont autorisées dans la configuration du serveur.

Un clic sur le bouton `Nouvelle partie` ouvre une fenêtre où sont affichées les options pour créer une nouvelle partie:
- Choix du groupe (si le groupe choisi a été créé avec un modèle de création de partie, les champs suivants s'adaptent aux options de ce modèle : voir « Création d'une partie dans un groupe doté d'un modèle de création de partie »)
- Nom de la partie
- Mot de passe (optionnel)
- Illustration de la partie (optionnel)
- Nombre de joueurs minimum pour démarrer la partie (0 pour aucun minimum ; il ne peut pas dépasser le nombre de joueurs maximum)
- Nombre de joueurs maximum
- Nombre d'observateurs maximum
- Modèle de création de joueur (optionnel, proposé lorsque le serveur définit au moins un modèle)
- Un bouton `Créer` pour créer la partie

##### frontend au niveau d'accès `ADMIN`

Il s'agit du niveau d'accès au serveur avec authentification en tant qu'utilisateur de rôle `ADMIN`. À ce niveau, la zone principale du frontend est organisée comme suit:
- Le nom du serveur est affiché en haut de la page, en tant que titre.
- Un bouton `Nouvelle partie` permettant de créer une nouvelle partie.
- Un bouton `Nouveau groupe`permettant de créer un nouveau groupe.
- Une zone "Groupes du serveur" où sont affichés les groupes du serveur.
- Une zone "Parties sans groupe" où sont affichées les parties orphelines, si celles-ci sont autorisées dans la configuration du serveur.

Un clic sur le bouton `Nouvelle partie` ouvre une fenêtre où sont affichées les options pour créer une nouvelle partie:
- Choix du groupe (si le groupe choisi a été créé avec un modèle de création de partie, les champs suivants s'adaptent aux options de ce modèle : voir « Création d'une partie dans un groupe doté d'un modèle de création de partie »)
- Nom de la partie
- Mot de passe (optionnel)
- Illustration de la partie (optionnel)
- Nombre de joueurs minimum pour démarrer la partie (0 pour aucun minimum ; il ne peut pas dépasser le nombre de joueurs maximum)
- Nombre de joueurs maximum
- Nombre d'observateurs maximum
- Modèle de création de joueur (optionnel, proposé lorsque le serveur définit au moins un modèle)
- Un bouton `Créer` pour créer la partie

Un clic sur le bouton `Nouveau groupe` ouvre une zone où sont affichées les options pour créer un nouveau groupe:
- Nom du groupe
- Mot de passe (optionnel)
- Illustration du groupe (optionnel)
- Adminstrateurs du groupe: liste à choix multiples parmi les utilisateurs du serveur (par défaut: l'utilisateur administrateur qui crée le groupe)
- Modèle de création de partie (optionnel, proposé lorsque le serveur offre la fonctionnalité `game_factory` et définit au moins un modèle de création de partie): liste déroulante des modèles de création de partie du serveur, présentés par leur nom, avec le choix "Aucun" par défaut
- Un bouton `Créer` pour créer le groupe

> Le modèle de création de partie choisi est transmis au serveur lors de la création du groupe (champ `game_factory_template_id` de la requête `GROUP_CREATE`). Le groupe reçoit alors une factory de parties construite à partir d'une copie des options du modèle : une modification ou une suppression ultérieure du modèle est sans effet sur le groupe. Toutes les parties créées ensuite dans ce groupe le sont au travers du formulaire construit à partir de ces options (voir « Création d'une partie dans un groupe doté d'un modèle de création de partie »). Le modèle peut ensuite être remplacé ou retiré depuis la fenêtre `Modifier le groupe`, tant que le groupe ne compte aucune partie.

#### Zone principale en mode "Gestion des utilisateurs"

Ce mode, accessible uniquement par l'administrateur du serveur, permet de gérer les comptes utilisateurs. Il est accessible en cliquant sur le bouton `Gestion des utilisateurs` dans la zone de menu. Il affiche:
- Un bouton `Créer un utilisateur`, qui ouvre la même fenêtre que la création de compte depuis la zone de connexion, avec en plus le choix du rôle du compte: joueur (par défaut) ou administrateur du serveur. Cette création reste possible lorsque la création de compte est interdite dans les réglages du serveur.
- La liste des comptes enregistrés sur le serveur, avec l'avatar (image de 32 pixels par défaut) et le rôle de chacun. Chaque compte de la liste propose:
  - Un bouton `Modifier`, qui ouvre une fenêtre permettant de changer le mot de passe (laisser vide pour le conserver), le rôle, la langue et l'avatar du compte. Le nom du compte y est affiché sans pouvoir être modifié, le protocole du serveur multiplayer ne permettant pas de renommer un compte.
  - Un bouton `Supprimer`, qui supprime le compte après confirmation. Les personnalisations du compte stockées par le frontend (langue, avatar...) sont supprimées avec lui.
- L'administrateur ne peut ni modifier son propre rôle ni supprimer son propre compte, afin que le serveur ne se retrouve pas sans administrateur.

#### Zone principale en mode "Modèle de création de joueur"

Ce mode, accessible uniquement par l'administrateur du serveur, permet de gérer les modèles de création de joueur du serveur. Il est accessible en cliquant sur le bouton `Modèle de création de joueur` dans la zone de menu, qui n'est proposé que si le serveur offre cette fonctionnalité. Un modèle définit les options du formulaire que remplit chaque utilisateur rejoignant en tant que joueur une partie créée à partir de ce modèle (voir la création d'une partie). Le mode affiche:
- Un bouton `Nouveau modèle`, qui ouvre la fenêtre d'édition d'un modèle vide.
- La liste des modèles du serveur, avec leur nombre d'options. Chaque modèle de la liste propose:
  - Un bouton `Modifier`, qui ouvre la fenêtre d'édition du modèle. Les modifications ne concernent que les parties créées ensuite à partir du modèle.
  - Un bouton `Supprimer`, qui supprime le modèle après confirmation. Les parties déjà créées à partir du modèle conservent leur formulaire.

La fenêtre d'édition d'un modèle comporte le nom du modèle et la liste de ses options, qui peuvent être ajoutées, retirées et réordonnées. Chaque option comporte:
- Son type: case à cocher, nombre, liste de choix ou texte
- Son nom, qui devient la clé sous laquelle la valeur est rangée dans le joueur (deux options ne peuvent donc pas porter le même nom)
- L'emplacement de sa valeur dans le joueur: le nom du joueur (options de type texte ou liste uniquement), son état statique ou son état dynamique
- Une case à cocher indiquant si une même valeur ne peut être portée que par un seul joueur de la partie
- Une case à cocher "option cachée" (décochée par défaut) indiquant si l'option est masquée du formulaire de création de joueur
- Une description (optionnelle)
- Les paramètres propres à son type: minimum, maximum et incrément pour un nombre ; choix possibles (un par ligne) pour une liste
- Une valeur par défaut (optionnelle, la première valeur disponible étant retenue sinon), pouvant utiliser les constantes d'exécution de la bibliothèque `multiplayer` (`%%USERNAME%%`, `%%RANDOM_NUMBER%%`, `%%RANDOM_CHOICE%%`...)

La cohérence de chaque option est contrôlée par le frontend avant l'envoi du modèle ; les autres règles (utilisation des constantes d'exécution, valeur par défaut hors des valeurs possibles...) sont contrôlées par le serveur multiplayer, dont le message d'erreur est alors affiché.

#### Zone principale en mode "Modèle de création de partie"

Ce mode, accessible uniquement par l'administrateur du serveur, permet de gérer les modèles de création de partie du serveur (objets `GameFactoryTemplate` de la bibliothèque `multiplayer`). Il est accessible en cliquant sur le bouton `Modèle de création de partie` dans la zone de menu, qui n'est proposé que si le serveur offre cette fonctionnalité. Un modèle définit les options du formulaire que remplit chaque utilisateur créant une partie dans un groupe créé à partir de ce modèle (voir la création d'un groupe, et la création d'une partie dans un groupe doté d'un modèle de création de partie). Ce mode fonctionne de la même manière que le mode "Modèle de création de joueur", et affiche:
- Un bouton `Nouveau modèle`, qui ouvre la fenêtre d'édition d'un modèle vide.
- La liste des modèles de création de partie du serveur, avec leur nombre d'options. Chaque modèle de la liste propose:
  - Un bouton `Modifier`, qui ouvre la fenêtre d'édition du modèle. Les modifications ne concernent que les groupes créés ensuite à partir du modèle.
  - Un bouton `Supprimer`, qui supprime le modèle après confirmation. Les groupes déjà créés à partir du modèle conservent leur formulaire de création de partie.

La fenêtre d'édition d'un modèle comporte le nom du modèle et la liste de ses options, qui peuvent être ajoutées, retirées et réordonnées. Chaque option comporte:
- Son type: case à cocher, nombre, liste de choix ou texte
- Son nom, qui devient la clé sous laquelle la valeur est rangée dans l'état statique ou dynamique de la partie (deux options ne peuvent donc pas porter le même nom)
- L'emplacement de sa valeur dans la partie: un attribut de la partie, son état statique ou son état dynamique. Les attributs de la partie proposés, et les types d'option qu'ils acceptent, sont les suivants:
  - Nom de la partie: texte ou liste
  - Nombre de joueurs minimum, nombre de joueurs maximum, nombre d'observateurs maximum: nombre entier (minimum, maximum et incrément entiers)
  - Tour par tour: case à cocher
  - Modèle de création de joueur de la partie: texte ou liste. Pour une liste, les choix possibles sont sélectionnés parmi les modèles de création de joueur du serveur, présentés par leur nom ; c'est l'identifiant du modèle qui est transmis au serveur.
  - Mot de passe de la partie, mot de passe des observateurs: texte
  
  Un même attribut de la partie ne peut être associé qu'à une seule option du modèle. Tous les attributs de la partie sont proposés quel que soit le type déjà choisi pour l'option : choisir un attribut qui n'accepte pas ce type fait passer l'option au type qu'il accepte (par exemple un nombre pour le nombre maximal de joueurs, une case à cocher pour le tour par tour).
- Une case à cocher indiquant si une même valeur ne peut être portée que par une seule partie du groupe (la valeur redevient disponible dès que la partie qui la porte est retirée du groupe)
- Une case à cocher "option cachée" (décochée par défaut) indiquant si l'option est masquée du formulaire de création de partie. Une option cachée reçoit toujours sa valeur par défaut (ou, à défaut, sa première valeur disponible), que le créateur de la partie ne peut pas modifier : le serveur ignore toute valeur fournie pour elle. Associée à un attribut de la partie, elle permet d'imposer cet attribut à toutes les parties du groupe, par exemple le caractère tour par tour ou le nombre maximal de joueurs.
- Une description (optionnelle)
- Les paramètres propres à son type: minimum, maximum et incrément pour un nombre ; choix possibles (un par ligne) pour une liste
- Une valeur par défaut (optionnelle, la première valeur disponible étant retenue sinon), pouvant utiliser les constantes d'exécution de la bibliothèque `multiplayer` (`%%USERNAME%%`, `%%GROUPNAME%%`, `%%RANDOM_NUMBER%%`, `%%RANDOM_CHOICE%%`...). La constante `%%GAMENAME%%` est remplacée par une chaîne vide, aucune partie n'existant encore au moment de l'évaluation. Pour une option à valeur unique associée au nom de la partie, il est recommandé d'utiliser une valeur par défaut variable, par exemple `Partie_%%RANDOM_NUMBER%%`.

La cohérence de chaque option (compatibilité entre le type de l'option et l'attribut de la partie choisi, attribut associé à plusieurs options, valeurs entières pour les nombres de joueurs et d'observateurs...) est contrôlée par le frontend avant l'envoi du modèle ; les autres règles (utilisation des constantes d'exécution, valeur par défaut hors des valeurs possibles...) sont contrôlées par le serveur multiplayer, dont le message d'erreur est alors affiché. Les modèles de création de partie sont échangés avec le serveur au travers des requêtes `FACTORY_TEMPLATE_*` du protocole, avec le type de modèle `game_factory`.

#### Zone principale en mode "Réglages du serveur"

Ce mode, accessible uniquement par l'administrateur du serveur, permet de configurer les paramètres du frontend et ceux du serveur multiplayer. Il est accessible en cliquant sur le bouton `Réglages du serveur` dans la zone de menu. La page présente deux sections distinctes, chacune avec son propre bouton d'enregistrement. Dans la section du serveur, chaque case à cocher porte un libellé court et une pastille d'information : en glissant le curseur sur la pastille, une petite fenêtre détaille la signification et les effets du paramètre. Cette fenêtre reste toujours dans la partie visible du navigateur, en s'ouvrant au-dessus de la pastille lorsqu'il n'y a pas assez de place en dessous.

La section `Paramètres du frontend` contient le nom et l'icône du site affichés dans la barre de navigation du navigateur, ainsi que la taille maximale d'un avatar téléversé, en mégaoctets (10 par défaut) : ces réglages sont locaux au frontend, propres au profil du serveur utilisé, et sont enregistrés dans son `frontend-server.json`. Le nom du site est vide par défaut : le navigateur affiche alors le nom du serveur multiplayer connecté, ou `frontend` lorsque le frontend n'est pas connecté. Saisir un nom remplace ce nom automatique. L'icône du site se choisit dans un panel de dix icônes prédéfinies disposées en deux lignes de cinq ; l'icône par défaut est le dé. Une image personnelle ICO, BMP, JPEG ou PNG peut être téléversée à la place, avec la même taille maximale que celle d'un avatar, et doit être recadrée en carré comme pour un avatar. Elle comporte un bouton `Enregistrer les paramètres du frontend`.

La section `Paramètres du serveur multiplayer` est divisée en six groupes :
- `Identification` : nom du serveur et mot de passe du serveur.
- `Persistance` : une case `Activer la persistance` active ou désactive la persistance sur le serveur et révèle un choix exclusif entre `Sauvegarde périodique` et `Sauvegarde immédiate` (le fichier de sauvegarde est écrit après chaque modification d'un objet sérialisé), présenté sous la forme d'un interrupteur placé entre les deux libellés, celui qui est choisi étant mis en surbrillance. La sauvegarde périodique utilise une périodicité en secondes (3600 par défaut). L'activation utilise le format choisi au démarrage du serveur (JSON par défaut) et enregistre son chemin dans le fichier de sauvegarde, afin que la persistance soit restaurée au prochain démarrage.
- `Accès invité` : création de compte (en cas d'interdiction, seul l'administrateur du serveur peut créer des comptes), création de partie, jeu et observation d'une partie pour les clients connectés avec une connexion de niveau `BASE`, c'est-à-dire sans utilisateur authentifié.
- `Parties terminées` : une case `Autoriser la suppression des parties terminées` autorise ou interdit la suppression définitive des parties terminées. Lorsqu'elle est cochée, elle découvre un formulaire de type « radio » dont les trois choix s'excluent mutuellement : `Par l'administrateur du serveur uniquement`, `Par l'administrateur du serveur et l'administrateur du groupe`, `Par l'administrateur du serveur, l'administrateur du groupe et le créateur de la partie`. Le premier choix est sélectionné par défaut et correspond au niveau d'autorisation `0` du serveur ; les deux autres correspondent aux niveaux `1` et `2`. La suppression d'une partie terminée est transmise au serveur par la requête `GAME_DELETE` (protocole, révision 2.2) ; une partie en cours ne peut jamais être supprimée et les parties en attente ont leur propre réglage.
- `Parties en attente` : une case `Autoriser la suppression des parties en attente` et le même choix exclusif des personnes autorisées, appliqués aux parties qui n'ont pas encore commencé. La suppression d'une partie en attente est transmise par la requête `GAME_DELETE_PENDING` (protocole, révision 2.3).
- `Divers` : parties orphelines, c'est-à-dire sans groupe, et visibilité des participants (joueurs et observateurs) des parties par tous, ou uniquement par les administrateurs du serveur, les administrateurs du groupe de chaque partie et le créateur de chaque partie (par défaut).

Un bouton `Enregistrer les paramètres du serveur` transmet les modifications au serveur multiplayer.

Toutes les modifications du serveur doivent être transmises au serveur multiplayer pour être prises en compte. Le nom du site, la référence de l'icône du site et la taille maximale des avatars sont, eux, enregistrés uniquement dans le fichier `frontend-server.json` du profil utilisé ; une icône personnelle est enregistrée dans le répertoire des images.
L'état de la configuration du serveur, telle qu'affichée sur cette page, est récupérée depuis le serveur multiplayer.

### Authentification et gestion des comptes utilisateurs

Les comptes utilisateurs sont gérés et stockés par le serveur multiplayer. Plus précisément, le serveur multiplayer gère:
- Le nom du compte
- Son mot de passe
- son e-mail
- son rôle

Ces informations **ne sont pas stockées** par le frontend. Ainsi, l'authentification oblige le frontend à interroger le serveur multiplayer pour vérifier que les informations de connexion sont valides. De même, les modifications apportées au mot de passe et à l'e-mail doivent être transmises au serveur multiplayer pour être prises en compte.

Toutefois, le frontend stocke les éléments de personnalisation de l'utilisateur vis-à-vis de son interface utilisateur, comme la langue et l'avatar. Ces informations sont stockées dans le fichier `frontend-data.json` du profil du serveur utilisé. Le nom du compte, unique, est utilisé pour différencier les éléments de personnalisation de chaque compte ; deux serveurs ayant un compte du même nom ne les partagent donc pas, puisque chaque serveur a son propre profil.