import { Course } from './course.model';

export interface User {
  id: number;
  fullName: string;
  email: string;
  role?: string;
  active: boolean;
  profils: string[];
  permissions: string[];
  createdAt?: string;
  updatedAt?: string;
  lastLoginAt?: string;
  // Date de la photo de profil (sert à rafraîchir l'image après un changement)
  avatarVersion?: string;
  courses?: Course[];
}
