# Tester une caméra depuis le dépôt public

Depuis la racine du dépôt, exécutez `python -m matrix_connectors list` avec Python 3.11 ou plus récent. L’identification et la résolution fonctionnent indépendamment du logiciel de surveillance. Pour une caméra RTSP dont vous connaissez déjà l’adresse, utilisez directement le formulaire de Matrix.

Pour une caméra ONVIF Media1, créez un fichier local non suivi `local/camera.json` avec par exemple `{"host":"192.168.1.40","https":true}`. Utilisez l’adresse de votre caméra. Lancez `python -m matrix_connectors diagnose onvif --config local/camera.json --user lecteur`. Le mot de passe est demandé dans le terminal. Consultez les [réglages propres aux connecteurs](research.md) pour Axis et le relais HTTP MJPEG.

Ouvrez Matrix, puis exécutez `matric api enable` dans votre session. Vous pouvez enregistrer la caméra sur une édition dotée de l’API locale v1 avec `python -m matrix_connectors register onvif --config local/camera.json --user lecteur --name Entree`. Le SDK sélectionne automatiquement le transport local disponible. Le renouvellement de l’adresse en conservant la caméra nécessite une édition prenant en charge `camera-update ID -`. Conservez l’identifiant retourné. Vérifiez ensuite l’image et l’audio disponible. Pour une simulation locale, suivez le [guide de test](testing.md).

Pour ajouter une compatibilité avec Codex, ouvrez ce dépôt, fournissez la référence exacte de la caméra et sa documentation publique, puis demandez une implémentation conforme à AGENTS.md. Testez sur l’appareil avant de déclarer une compatibilité matérielle. Dans la pull request, indiquez le micrologiciel, les fonctionnalités effectivement observées et les limites.
