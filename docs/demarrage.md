# Installer durablement une caméra

Ouvrez l’édition de Matric à utiliser, puis exécutez `matric api help`. La présence de `connector-install` indique que cette édition dispose du gestionnaire. Utilisez le chemin absolu de la CLI si plusieurs éditions sont présentes. Pour une caméra avec une adresse RTSP permanente déjà connue, l’ajout direct dans Matric suffit.

Le MSI Windows installe la CLI `matric.exe` à la racine du dossier Matric. Si Windows ne la trouve pas dans le PATH, ce fragment PowerShell lit le dossier choisi lors de l’installation et vérifie la CLI. Utilisez ensuite `& $matric api …` dans PowerShell et `--matric "$matric"` avec le kit. Sous Linux, le paquet fournit `/usr/bin/matric`.

```powershell
$install = Get-ItemPropertyValue -Path 'HKCU:\Software\Matrix NPU\Matric Installer' -Name InstallFolder
$matric = Join-Path $install 'matric.exe'
& $matric api help
```

Pour ONVIF, créez un fichier local non suivi `local/camera.json` avec l’adresse de votre caméra, par exemple `{"host":"192.168.1.40","https":true}`. Une autorité de certification privée peut être indiquée par `ca_file`. Choisissez un interpréteur Python 3.11+ installé durablement. Dans le dépôt public ou le kit extrait, exécutez les commandes suivantes.

```console
python tools/bundle.py onvif local/onvif-package
python -m matrix_connectors diagnose onvif --config local/camera.json --user lecteur
matric api enable
python -m matrix_connectors install local/onvif-package --name Entree --config local/camera.json --user lecteur
```

L’installation retourne un identifiant d’instance et laisse le connecteur désactivé. Remplacez INSTANCE par cet identifiant dans les commandes suivantes. L’activation lance l’identification puis l’ajout de la caméra. Le champ `camera_id` de son état donne l’identifiant utilisable pour lire une image ou un enregistrement.

```console
matric api connector-enable INSTANCE
matric api connector INSTANCE
matric api connectors
matric api desktop-autostart on
```

La dernière commande est facultative. Elle démarre **Matric** à l’ouverture de votre session Windows ou Linux. Matric relance ensuite les connecteurs activés dans l’espace ouvert. Le terminal, le dépôt public et Codex peuvent être fermés. Conservez l’interpréteur installé, les bibliothèques du relais éventuel et les fichiers CA référencés par la configuration. L’API de données se referme au prochain démarrage. Pour la fermer dès maintenant, utilisez `matric api disable`.

Pour Axis, remplacez `onvif` par `axis` et renseignez le profil VAPIX. ONVIF transmet à Matric la durée d’un bail fini et Matric renouvelle alors l’adresse à mi-bail. Pour un fournisseur qui omet la durée, ajoutez `--refresh-seconds 60` à la **construction** du paquet, en choisissant un intervalle adapté à la durée de validité de l’adresse. Pour HTTP MJPEG, construisez le paquet `mjpeg`, indiquez le chemin HTTP et un port de relais local libre, et utilisez l’interpréteur possédant PyGObject/GStreamer. La procédure et les paramètres figurent dans le [guide des caméras](research.md).

Pour corriger les paramètres, désactivez l’instance avec `matric api connector-disable INSTANCE`, puis utilisez `matric api connector-configure INSTANCE -` avec un objet JSON sur stdin contenant la nouvelle configuration complète sous `config`. Omettre `secrets` conserve les identifiants. Fournir `secrets` les remplace. Réactivez ensuite la même instance pour garder son historique. La désinstallation volontaire se fait avec `matric api connector-uninstall INSTANCE` et retire aussi l’admission de caméra associée. Pour suspendre temporairement la caméra, utilisez la désactivation.

Pour ajouter un fabricant avec Codex, fournissez le modèle, le micrologiciel et la documentation publique. Le [contrat et le modèle](protocol.md) permettent d’implémenter, tester et installer un traducteur depuis ce seul dépôt.
