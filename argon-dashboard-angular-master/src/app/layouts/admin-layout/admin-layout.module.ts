import { NgModule } from '@angular/core';
import { HttpClientModule } from '@angular/common/http';import { RouterModule } from '@angular/router';
import { CommonModule } from '@angular/common';
import { FormsModule, ReactiveFormsModule } from '@angular/forms';

import { ClipboardModule } from 'ngx-clipboard';

import { AdminLayoutRoutes } from './admin-layout.routing';
import { DashboardComponent } from '../../pages/dashboard/dashboard.component';
import { UserProfileComponent } from '../../pages/user-profile/user-profile.component';
import { TablesComponent } from '../../pages/tables/tables.component';
import { NgbModule } from '@ng-bootstrap/ng-bootstrap';
import { HasPermissionDirective } from '../../directives/has-permission.directive';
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
import { BarChartComponent } from '../../pages/statistics/bar-chart/bar-chart.component';
import { UserStatisticsComponent } from '../../pages/statistics/user-statistics/user-statistics.component';
import { EngagementComponent } from '../../pages/engagement/engagement.component';
import { SlidesEditorComponent } from '../../pages/courses/slides-editor/slides-editor.component';
import { QuizFormComponent } from '../../pages/quizzes/quiz-form/quiz-form.component';
import { PaginatePipe, PaginationComponent } from '../../components/pagination/pagination.component';
// import { ToastrModule } from 'ngx-toastr';

@NgModule({
  imports: [
    CommonModule,
    RouterModule.forChild(AdminLayoutRoutes),
    FormsModule,
    ReactiveFormsModule,
    HttpClientModule,
    NgbModule,
    ClipboardModule
  ],
  declarations: [
    DashboardComponent,
    UserProfileComponent,
    TablesComponent,
    HasPermissionDirective,
    UserListComponent,
    UserFormComponent,
    UserPermissionsComponent,
    ProfilListComponent,
    ProfilFormComponent,
    ProfilPermissionsComponent,
    CourseListComponent,
    CourseFormComponent,
    CourseStudioComponent,
    CourseDetailsComponent,
    QuizFormComponent,
    SlidesEditorComponent,
    PublicationsComponent,
    BarChartComponent,
    UserStatisticsComponent,
    EngagementComponent,
    PaginationComponent,
    PaginatePipe
  ]
})

export class AdminLayoutModule {}
