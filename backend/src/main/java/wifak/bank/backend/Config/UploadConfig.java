package wifak.bank.backend.Config;

import jakarta.servlet.MultipartConfigElement;
import org.springframework.boot.web.servlet.MultipartConfigFactory;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Configuration;
import org.springframework.util.unit.DataSize;

/**
 * Taille maximale des fichiers importés (vidéos des cours : jusqu'à 600 Mo).
 */
@Configuration
public class UploadConfig {

    @Bean
    public MultipartConfigElement multipartConfigElement() {
        MultipartConfigFactory factory = new MultipartConfigFactory();
        factory.setMaxFileSize(DataSize.ofMegabytes(600));
        factory.setMaxRequestSize(DataSize.ofMegabytes(610));
        // Au-delà de 2 Mo, le fichier est écrit sur le disque pendant l'envoi (pas en mémoire).
        factory.setFileSizeThreshold(DataSize.ofMegabytes(2));
        return factory.createMultipartConfig();
    }
}
