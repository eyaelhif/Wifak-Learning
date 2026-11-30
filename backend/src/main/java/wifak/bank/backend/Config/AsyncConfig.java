package wifak.bank.backend.Config;

import org.springframework.context.annotation.Configuration;
import org.springframework.web.servlet.config.annotation.AsyncSupportConfigurer;
import org.springframework.web.servlet.config.annotation.WebMvcConfigurer;

import java.time.Duration;

/**
 * Réponses en direct de l'assistant IA (StreamingResponseBody) : sur un ordinateur sans carte
 * graphique, la rédaction d'une réponse par le modèle local peut durer plus d'une minute. Le délai
 * par défaut d'une réponse asynchrone (30 s avec Tomcat) couperait la réponse en cours.
 */
@Configuration
public class AsyncConfig implements WebMvcConfigurer {

    @Override
    public void configureAsyncSupport(AsyncSupportConfigurer configurer) {
        configurer.setDefaultTimeout(Duration.ofMinutes(5).toMillis());
    }
}
