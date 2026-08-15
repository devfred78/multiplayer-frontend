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

## Spécifications d'implémentation

La communication entre multiplayer-frontend et le serveur multiplayer utilise le [protocole défini dans la documentation de la bibliothèque multiplayer](https://github.com/devfred78/multiplayer/blob/main/PROTOCOLE.md). Ce protocole est implémenté dans les objets du module `client` de la bibliothèque multiplayer, notamment dans la classe `GameClient`. L'usage de ce module est donc requis pour la réalisation de multiplayer-frontend.

Les caractéristiques du frontend sont sauvegardées dans le fichier `frontend.json`, qui est un fichier JSON qui contient un objet avec les caractéristiques du frontend. Le fichier est lu au démarrage du frontend (ou est créé s'il n'existe pas), et est mis à jour à chaque fois que les caractéristiques sont modifiées. Dans la suite du document, il est précisé quelles caractéristiques sont sauvegardées.

## Spécifications fonctionnelles

### Définitions

#### Rôle d'un utilisateur

Le rôle d'un utilisateur est une caractéristique qui définit les droits et les permissions de l'utilisateur authentifié sur le serveur multiplayer. Il peut être utilisé pour contrôler l'accès aux fonctionnalités du serveur multiplayer, ou pour personnaliser l'interface utilisateur en fonction du rôle de l'utilisateur.

Un utilisateur multiplayer peut avoir les rôles suivants:
- "Joueur" ou `PLAYER`: un joueur standard qui peut rejoindre et participer à des parties
- "Administrateur de groupe" ou `GROUP_ADMIN`: un joueur qui peut gérer les parties au sein des groupes qui lui sont assignés. Ce rôle inclut les permissions de "Joueur".
- "Administrateur de serveur" ou `ADMIN`: un utilisateur qui a un accès administratif complet au serveur. Ce rôle englobe le rôle d' "administrateur de groupe".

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

L'ensemble des langues disponibles est sauvegardé dans le fichier `frontend.json`.

Les textes de l'interface utilisateur sont sauvegardés, pour chaque langue, dans un fichier JSON dont le nom est au format `frontend_<langue>.lng`.

La langue par défaut est l'anglais. Une fois connecté, l'utilisateur peut choisir sa langue. Celle-ci est sauvegardée dans le fichier `frontend.json`. À la prochaine connexion, l'interface utilisateur sera affichée automatiquement dans la langue choisie.

### Interface utilisateur

La fenêtre est découpée en 3 zones :
- La zone de menu, située à gauche de la fenêtre, sous la forme d'une barre latérale de taille fixe:
- La zone de connexion, située en haut à droite de la fenêtre, sous la forme d'une zone rectangulaire escamotable;
- La zone principale, qui correspond au reste de la fenêtre.

#### Zone de menu

La zone de menu présente, tout en haut, une sous-zone dans laquelle sont situées les caractéristiques du serveur multiplayer. Les caractéristiques affichées dépendent du rôle de l'utilisateur connecté. Voir le chapitre dédié plus bas pour plus de précisions.

#### Zone de connexion

La zone de connexion se présente comme une petite zone d'une ligne de hauteur, et de largeur dépendante de ce qui y est affiché.

Avant connexion, il y est affiché simplement "non connecté" (ou l'équivalent dans la langue choisie).

Après connexion, il y est affiché le nom d'utilisateur connecté, ainsi qu'une petite image représentant l'avatar de l'utilisateur.

Lorsque l'utilisateur passe la souris sur cette zone, alors celle-ci s'agrandit vers le bas, pour afficher les éléments suivants:
- Si l'utilisateur n'est pas connecté:
     - Un champ de saisie de nom d'utilisateur
     - Un champ de saisie de mot de passe
     - Un bouton de connexion
     - Un bouton de création de compte

> Un clic sur le bouton de création de compte ouvre une fenêtre avec les champs de saisie suivants:
> - Nom d'utilisateur
> - Mot de passe
> - Confirmation du mot de passe
> - e-mail (optionnel)
> - Une liste déroulante permettant de choisir la langue de l'utilisateur. Chaque élément de cette liste est présenté par un petit drapeau, suivi du nom de la langue dans la langue actuelle de l'utilisateur. Par exemple, pour l'anglais, le drapeau sera celui de l'Angleterre, et le nom de la langue sera "English" si l'utilisateur est actuellement configuré en anglais, ou "Anglais" s'il est en français.
> - Un bouton "Avatar" permettant de choisir l'avatar de l'utilisateur. À l'appui sur ce bouton, une zone rectangulaire s'affiche en surbrillance, avec une ensemble de plusieurs images au format carré de 16 pixels de côté. Chaque image représente un avatar possible, et l'utilisateur peut choisir l'un d'entre eux en cliquant dessus. Ce choix est sauvegardé dans le fichier `frontend.json`

- Si l'utilisateur est connecté:
     - Le nom de l'utilisateur
     - L'avatar de l'utilisateur
     - Le rôle de l'utilisateur
     - Sa langue actuellement définie
     - Un bouton de modification de profil
     - Un bouton de déconnexion

> Un clic sur le bouton de modification de profil ouvre une fenêtre avec les champs de saisie suivants:
> - Mot de passe
> - Confirmation du mot de passe
> - e-mail (optionnel)
> - Une liste déroulante permettant de choisir la langue de l'utilisateur. 
> - Un bouton "Avatar" permettant de choisir l'avatar de l'utilisateur.
> - Un bouton "Enregistrer les modifications", qui permet de sauvegarder les modifications apportées aux champs de saisie:
>     - Le nouveau mot de passe est transmis au serveur multiplayer
>     - Le nouvel e-mail est transmis au serveur multiplayer
>     - La nouvelle langue est sauvegardée dans le fichier `frontend.json`
>     - Le nouvel avatar est sauvegardé dans le fichier `frontend.json`

### Authentification et gestion des comptes utilisateurs

Les comptes utilisateurs sont gérés et stockés par le serveur multiplayer. Plus précisément, le serveur multiplayer gère:
- Le nom du compte
- Son mot de passe
- son e-mail
- son rôle

Ces informations **ne sont pas stockées** par le frontend. Ainsi, l'authentification oblige le frontend à interroger le serveur multiplayer pour vérifier que les informations de connexion sont valides. De même, les modifications apportées au mot de passe et à l'e-mail doivent être transmises au serveur multiplayer pour être prises en compte.

Toutefois, le frontend stocke les éléments de personnalisation de l'utilisateur vis-à-vis de son interface utilisateur, comme la langue et l'avatar. Ces informations sont stockées dans le fichier `frontend.json`. Le nom du compte, unique, est utilisé pour différencier les éléments de personnalisation de chaque compte.