import { NgModule } from '@angular/core';
import { RouterModule, Routes } from '@angular/router';

import { AuthGuard } from './guards/auth.guard';

import { HomeComponent } from './pages/home/home.component';
import { CoursesComponent } from './pages/courses/courses.component';
import { ProgressComponent } from './pages/progress/progress.component';
import { CommunityComponent } from './pages/community/community.component';
import { ProfileComponent } from './pages/profile/profile.component';
import { AccessDeniedComponent } from './pages/access-denied/access-denied.component';
import { AiAnalysisComponent } from './pages/ai-analysis/ai-analysis.component';
import { CourseVideoComponent } from './pages/course-video/course-video.component';
import { CourseReadComponent } from './pages/course-read/course-read.component';

const routes: Routes = [
  { path: 'access-denied', component: AccessDeniedComponent },
  {
    path: 'frontoffice',
    canActivate: [AuthGuard],
    children: [
      { path: 'home', component: HomeComponent },
      { path: 'courses', component: CoursesComponent },
      // Même catalogue, limité aux cours vidéo (onglet « Vidéos » du menu)
      { path: 'videos', component: CoursesComponent, data: { mode: 'video' } },
      { path: 'courses/:id/ai', component: AiAnalysisComponent },
      { path: 'courses/:id/video', component: CourseVideoComponent },
      { path: 'courses/:id/read', component: CourseReadComponent },
      { path: 'progress', component: ProgressComponent },
      { path: 'community', component: CommunityComponent },
      { path: 'profile', component: ProfileComponent },
      { path: '', redirectTo: 'home', pathMatch: 'full' }
    ]
  },
  { path: '', redirectTo: 'frontoffice/home', pathMatch: 'full' },
  { path: '**', redirectTo: 'frontoffice/home' }
];

@NgModule({
  imports: [RouterModule.forRoot(routes)],
  exports: [RouterModule]
})
export class AppRoutingModule {}
