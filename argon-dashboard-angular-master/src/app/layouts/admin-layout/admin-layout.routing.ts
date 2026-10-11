import { Routes } from '@angular/router';

import { DashboardComponent } from '../../pages/dashboard/dashboard.component';
import { IconsComponent } from '../../pages/icons/icons.component';
import { UserProfileComponent } from '../../pages/user-profile/user-profile.component';
import { TablesComponent } from '../../pages/tables/tables.component';
import { UserListComponent } from '../../pages/users/user-list/user-list.component';
import { UserFormComponent } from '../../pages/users/user-form/user-form.component';
import { UserPermissionsComponent } from '../../pages/users/user-permissions/user-permissions.component';
import { ProfilListComponent } from '../../pages/profils/profil-list/profil-list.component';
import { ProfilFormComponent } from '../../pages/profils/profil-form/profil-form.component';
import { ProfilPermissionsComponent } from '../../pages/profils/profil-permissions/profil-permissions.component';
import { CourseListComponent } from '../../pages/courses/course-list/course-list.component';
import { CourseFormComponent } from '../../pages/courses/course-form/course-form.component';
import { CourseStudioComponent } from '../../pages/courses/course-studio/course-studio.component';
import { CourseDetailsComponent } from '../../pages/courses/course-details/course-details.component';
import { PublicationsComponent } from '../../pages/publications/publications.component';
import { UserStatisticsComponent } from '../../pages/statistics/user-statistics/user-statistics.component';
import { PermissionGuard } from '../../guards/permission.guard';
import { HomeGuard } from '../../guards/home.guard';
import { COURSE_PERMISSIONS } from '../../components/sidebar/sidebar.component';

export const AdminLayoutRoutes: Routes = [
    // L'ancien tableau de bord est supprimé : /admin/dashboard redirige vers
    // le « Tableau de bord » (/admin/tables) ou, à défaut, vers les cours.
    { path: 'dashboard',      component: DashboardComponent, canActivate: [HomeGuard] },
    { path: 'user-profile',   component: UserProfileComponent },
    {
        path: 'tables',
        component: TablesComponent,
        canActivate: [PermissionGuard],
        data: { permissions: ['VIEW_STATISTICS', 'MANAGE_USERS'] }
    },
    {
        path: 'icons',
        component: IconsComponent,
        canActivate: [PermissionGuard],
        data: { permissions: ['GENERATE_AI_CONTENT'] }
    },
    {
        path: 'users',
        component: UserListComponent,
        canActivate: [PermissionGuard],
        data: { permissions: ['MANAGE_USERS'] }
    },
    {
        path: 'users/new',
        component: UserFormComponent,
        canActivate: [PermissionGuard],
        data: { permissions: ['MANAGE_USERS'] }
    },
    {
        path: 'users/:id/edit',
        component: UserFormComponent,
        canActivate: [PermissionGuard],
        data: { permissions: ['MANAGE_USERS'] }
    },
    {
        // Statistiques détaillées d'un utilisateur
        path: 'users/:id/statistics',
        component: UserStatisticsComponent,
        canActivate: [PermissionGuard],
        data: { permissions: ['MANAGE_USERS', 'VIEW_STATISTICS'] }
    },
    {
        path: 'users/:id/permissions',
        component: UserPermissionsComponent,
        canActivate: [PermissionGuard],
        data: { permissions: ['MANAGE_USERS'] }
    },
    {
        path: 'users/:id/profils',
        component: UserPermissionsComponent,
        canActivate: [PermissionGuard],
        data: { permissions: ['MANAGE_USERS'] }
    },
    {
        path: 'profils',
        component: ProfilListComponent,
        canActivate: [PermissionGuard],
        data: { permissions: ['MANAGE_USERS', 'MANAGE_PROFILS'] }
    },
    {
        path: 'profils/new',
        component: ProfilFormComponent,
        canActivate: [PermissionGuard],
        data: { permissions: ['MANAGE_USERS', 'MANAGE_PROFILS'] }
    },
    {
        path: 'profils/:id/edit',
        component: ProfilFormComponent,
        canActivate: [PermissionGuard],
        data: { permissions: ['MANAGE_USERS', 'MANAGE_PROFILS'] }
    },
    {
        path: 'profils/:id/permissions',
        component: ProfilPermissionsComponent,
        canActivate: [PermissionGuard],
        data: { permissions: ['MANAGE_USERS', 'MANAGE_PROFILS'] }
    },
    {
        path: 'courses',
        component: CourseListComponent,
        canActivate: [PermissionGuard],
        data: { permissions: COURSE_PERMISSIONS }
    },
    {
        path: 'courses/new',
        component: CourseFormComponent,
        canActivate: [PermissionGuard],
        data: { permissions: ['MANAGE_USERS', 'CREATE_COURSE', 'VALIDATE_CONTENT', 'GENERATE_AI_CONTENT'] }
    },
    {
        path: 'courses/:id/edit',
        component: CourseFormComponent,
        canActivate: [PermissionGuard],
        data: { permissions: ['MANAGE_USERS', 'EDIT_COURSE', 'VALIDATE_CONTENT', 'GENERATE_AI_CONTENT'] }
    },
    {
        path: 'courses/:id/studio',
        component: CourseStudioComponent,
        canActivate: [PermissionGuard],
        data: { permissions: COURSE_PERMISSIONS }
    },
    {
        // Détails d'un cours : apprenants, progression, notes, quiz
        path: 'courses/:id/details',
        component: CourseDetailsComponent,
        canActivate: [PermissionGuard],
        data: { permissions: COURSE_PERMISSIONS }
    },
    {
        // Validation des demandes de publication des cours
        path: 'publications',
        component: PublicationsComponent,
        canActivate: [PermissionGuard],
        data: { permissions: ['VALIDATE_CONTENT', 'MANAGE_USERS'] }
    }
    // Page « Quiz » supprimée : les quiz sont générés par l'IA avec chaque cours.
];
