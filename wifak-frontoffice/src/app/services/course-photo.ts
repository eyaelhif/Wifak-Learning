/**
 * Photos d'illustration des cours (dossier assets/images/photos), choisies
 * selon la catégorie du cours. Pour utiliser vos propres photos, remplacez
 * simplement ces fichiers en gardant les mêmes noms.
 */
const PHOTOS = {
  conformite: 'assets/images/photos/conformite.jpg',
  digital: 'assets/images/photos/digital.jpg',
  leadership: 'assets/images/photos/leadership.jpg',
  risques: 'assets/images/photos/risques.jpg',
  ruban: 'assets/images/photos/wifak-ruban.jpg',
  siege: 'assets/images/photos/wifak-siege.jpg'
};

// Bandeau d'accueil : siège de Wifak Bank
export const HERO_PHOTO = PHOTOS.siege;
export const COMMUNITY_PHOTO = PHOTOS.leadership;
export const PROFILE_PHOTO = PHOTOS.ruban;

const ROTATION = [PHOTOS.ruban, PHOTOS.leadership, PHOTOS.digital, PHOTOS.risques, PHOTOS.conformite];

/** Photo d'un cours : son image si elle existe, sinon une photo selon la catégorie. */
export function coursePhoto(category?: string | null, index = 0, image?: string | null): string {
  if (image && image.trim()) {
    return image.trim();
  }
  const c = (category || '').toLowerCase();
  if (/(conform|lba|kyc|blanchiment|réglement|reglement)/.test(c)) { return PHOTOS.conformite; }
  if (/(sécurit|securit|digital|informatique|cyber|numérique|numerique)/.test(c)) { return PHOTOS.digital; }
  if (/(risque|crédit|credit|finance|trésor|tresor)/.test(c)) { return PHOTOS.risques; }
  if (/(management|leader|service client|relation|commercial)/.test(c)) { return PHOTOS.leadership; }
  return ROTATION[Math.abs(index) % ROTATION.length];
}
