# Planora — Lot Parking V2 + prévisualisation de 15 plans

Statut : **en validation sur test**, **non autorisé en production**.
Branche de travail : `Sorel91-patch-1`. Production et test exécutent des déploiements indépendants depuis cette branche : ne jamais supposer qu'un changement GitHub est automatiquement promu. Vérifier la révision Render avant toute publication.

## Périmètre du lot
1. Recherche de plans privilégiant un stationnement (le formulaire test suggère une voiture par défaut).
2. Positionner le stationnement du côté de l'entrée principale ; évaluer plusieurs implantations et rejeter les entrées éloignées, sous réserve d'accès piéton continu.
3. Limiter le temps d'exploration pour prévenir les requêtes trop lentes.
4. Bouton de **prévisualisation complète de 15 plans maximum sans paiement**, uniquement sur le site privé de test. L'endpoint `POST /api/test/all-plans` ne stocke pas de commande et ne lance aucun paiement/livraison.
5. Conserver intégralement le tunnel de paiement Stripe/Resend du parcours standard.

## Sécurité et paramètres de déploiement
- `PLANORA_PRIVATE_SITE=true` : instance privée de test et authentification admin. Jamais sur le site public sauf décision explicite.
- `PLANORA_TEST_ALL_PLANS=1` : active la prévisualisation de test **uniquement** lorsque le site est privé, sous authentification et avec une clé Stripe non live. Ce bouton est toujours interdit lorsque `STRIPE_SECRET_KEY` commence par `sk_live_` ou `rk_live_`, ou lorsque le site n'est pas privé, indépendamment du drapeau.
- `PLANORA_PARKING_V2=1` : active la nouvelle logique de stationnement. Valeur par défaut = actif sur site privé, inactif sur site public. Activer explicitement sur production **uniquement après la recette**.
- `PLANORA_TEST_ALL_PLANS=0` en production recommandé par défense en profondeur.
- Ne pas utiliser le bouton de test pour valider une vente : le tunnel Stripe doit faire l'objet d'un test séparé.
- Ne pas publier des résultats garantissant 15 plans si le catalogue n'en fournit pas autant.

## Recette bloquante avant toute promotion
- [ ] 20×30 m, 3 chambres, 1 voiture : résultats affichés en temps acceptable ; voitures côté rue ; entrée à proximité ; aucun chevauchement.
- [ ] 20×30 m, 3 chambres, 2 voitures : deux emplacements distincts, accessibles, près de l'entrée.
- [ ] 10×20 m, 3 chambres, 1 voiture : cheminement piéton, dégagement et cour conservés ou message clair d'impossibilité.
- [ ] 12,5×20 m et 15×20 m : cas de cour et parking ; vérifier orientations, porte, échelle.
- [ ] Comparer les 15 résultats : réellement différents, exacts ou alternatives identifiées, portes/fenêtres, stationnement visible.
- [ ] Bouton test : retourne au maximum 15 plans, aucun checkout/paiement ni événement GA4 purchase.
- [ ] Flux normal inchangé : 1 aperçu gratuit puis paiement test Stripe puis PDF par e-mail.
- [ ] Production : l'URL de prévisualisation `/api/test/all-plans` doit répondre 404 même si appelée directement.
- [ ] Logs Render : aucun timeout/BrokenPipe ; sous charge, erreurs lisibles.
- [ ] Vérifier le traitement des cas sans parking explicitement sélectionné et des parcelles incompatibles.
- [ ] Revérifier les contraintes d'accès, ventilation, portes, fenêtres et circulation avant vente de plans cotés.

## Mise en production — procédure
1. Geler le lot en **commit Git identifiable** / tag ou branche de release dédiée (à créer lors de la validation, ne pas promouvoir automatiquement tous les futurs commits de la branche).
2. Vérifier versions, variables d'environnement et différences entre la production et Test.
3. Déployer le commit approuvé sur Test, exécuter la recette entière et conserver résultats/captures.
4. Préparer un déploiement production contrôlé depuis la révision approuvée ; préconfigurer `PLANORA_PARKING_V2=1` en production, tout en gardant `PLANORA_TEST_ALL_PLANS=0`.
5. Confirmer avec le propriétaire le déploiement en production avant tout déclenchement.
6. Surveiller recherches, commandes, Webhook Stripe, envois PDF et taux d'échec ; rollback immédiat vers dernier commit stable si besoin.

## État des validations
- Code et configuration du bouton : implémentés.
- Tests fonctionnels des 15 plans : à réaliser.
- Validation ergonomique, géométrique et sécurité sur Test : à réaliser.
- Publication production : **non approuvée**.
