import { CourseReaderComponent } from './components/course-reader/course-reader.component';
import { NgModule } from '@angular/core';
import { BrowserModule } from '@angular/platform-browser';
import { FormsModule } from '@angular/forms';
import { HTTP_INTERCEPTORS, HttpClientModule } from '@angular/common/http';

import { AppRoutingModule } from './app-routing.module';
import { AppComponent } from './app.component';
import { JwtInterceptor } from './interceptors/jwt.interceptor';

import { NavbarComponent } from './components/navbar/navbar.component';
import { HomeComponent } from './pages/home/home.component';
import { CoursesComponent } from './pages/courses/courses.component';
import { ProgressComponent } from './pages/progress/progress.component';
import { CommunityComponent } from './pages/community/community.component';
import { ProfileComponent } from './pages/profile/profile.component';
import { AiAnalysisComponent } from './pages/ai-analysis/ai-analysis.component';
import { AssistantOrbComponent } from './components/assistant-orb/assistant-orb.component';
import { CourseAssistantPanelComponent } from './components/course-assistant-panel/course-assistant-panel.component';

import { ButtonModule } from 'primeng/button';
import { CardModule } from 'primeng/card';
import { InputTextModule } from 'primeng/inputtext';
import { AccessDeniedComponent } from './pages/access-denied/access-denied.component';
import { CourseVideoComponent } from './pages/course-video/course-video.component';
import { CourseReadComponent } from './pages/course-read/course-read.component';
import { PaginatePipe, PaginationComponent } from './components/pagination/pagination.component';
import { DeadlineCalendarComponent } from './components/deadline-calendar/deadline-calendar.component';

@NgModule({
  declarations: [
    AppComponent,
    NavbarComponent,
    HomeComponent,
    CoursesComponent,
    ProgressComponent,
    CommunityComponent,
    ProfileComponent,
    AiAnalysisComponent,
    AssistantOrbComponent,
    CourseAssistantPanelComponent,
    AccessDeniedComponent,
    CourseVideoComponent,
    CourseReadComponent,
    PaginationComponent,
    DeadlineCalendarComponent,
    CourseReaderComponent,
    PaginatePipe,
  ],
  imports: [
    BrowserModule,
    FormsModule,
    HttpClientModule,
    AppRoutingModule,
    ButtonModule,
    CardModule,
    InputTextModule,
  ],
  providers: [
    {
      provide: HTTP_INTERCEPTORS,
      useClass: JwtInterceptor,
      multi: true
    }
  ],
  bootstrap: [AppComponent]
})
export class AppModule { }
