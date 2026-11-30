package wifak.bank.backend;

import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import org.junit.jupiter.api.Assumptions;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.MethodOrderer;
import org.junit.jupiter.api.Order;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.TestMethodOrder;
import org.springframework.test.util.ReflectionTestUtils;
import org.springframework.test.web.servlet.MockMvc;
import org.springframework.test.web.servlet.MvcResult;
import org.springframework.test.web.servlet.setup.MockMvcBuilders;
import org.springframework.web.server.ResponseStatusException;
import wifak.bank.backend.Controllers.EngagementController;
import wifak.bank.backend.Repositories.CourseRepository;
import wifak.bank.backend.Repositories.UserRepository;
import wifak.bank.backend.entities.User;

import java.net.HttpURLConnection;
import java.net.URL;
import java.util.List;

import static org.junit.jupiter.api.Assertions.*;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.when;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.get;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.post;

/**
 * Intégration RÉELLE Spring -> service Python (engagement V2), sans base de données : les dépôts JPA sont
 * simulés (Mockito), le service Python tourne réellement.
 *
 * Par défaut, le test vise une INSTANCE DE TEST isolée (http://127.0.0.1:8011/api/v1), lancée par
 * {@code python -m scripts.engagement_it_server} : profils V2 calculés sur le jeu de démonstration, dans un dossier
 * séparé. Il ne vise jamais le service de la plateforme (port 8001) sans le dire : ENGAGEMENT_IT_URL permet de
 * changer d'adresse, et le test « Recalculer » (qui REMPLACE les résultats du service visé) refuse de tourner
 * contre le port 8001 sauf ENGAGEMENT_IT_ALLOW_PLATFORM=1.
 *
 * Ordre fixé : les tests en lecture d'abord, « Recalculer » en dernier (il modifie l'état du service).
 * Service Python injoignable : tests ignorés (Skipped, jamais comptés comme réussis).
 */
@TestMethodOrder(MethodOrderer.OrderAnnotation.class)
class EngagementControllerIntegrationTest {

    private static final String PY = System.getenv().getOrDefault("ENGAGEMENT_IT_URL", "http://127.0.0.1:8011/api/v1");
    private final ObjectMapper mapper = new ObjectMapper();
    private MockMvc mvc;
    private EngagementController controller;

    @BeforeEach
    void setUp() {
        Assumptions.assumeTrue(up(PY + "/engagement/summary"), "service Python indisponible : " + PY);
        UserRepository users = mock(UserRepository.class);
        CourseRepository courses = mock(CourseRepository.class);
        User u = new User();
        u.setId(10000L);
        u.setFullName("Employé Test");
        when(users.findAllById(any())).thenReturn(List.of(u));
        when(courses.findAllById(any())).thenReturn(List.of());
        controller = new EngagementController(users, courses, mapper);
        ReflectionTestUtils.setField(controller, "aiServiceUrl", PY);
        mvc = MockMvcBuilders.standaloneSetup(controller).build();
    }

    private static boolean up(String url) {
        try {
            HttpURLConnection c = (HttpURLConnection) new URL(url).openConnection();
            c.setConnectTimeout(1500);
            return c.getResponseCode() < 500;
        } catch (Exception e) {
            return false;
        }
    }

    private JsonNode json(MvcResult r) throws Exception {
        return mapper.readTree(r.getResponse().getContentAsByteArray());
    }

    /**
     * Précondition explicite : le service visé doit tenir des profils V2 (version 2, au moins un apprenant).
     * Sinon le test échoue avec la cause (et non plus avec « expected 2 but was 1 » ou une NullPointerException).
     */
    private JsonNode requireV2Profiles() throws Exception {
        JsonNode body = json(mvc.perform(get("/api/engagement/profiles")).andReturn());
        int version = body.path("version").asInt();
        int n = body.path("apprenants").size();
        if (version != 2 || n == 0) {
            fail("Le service Python " + PY + " ne contient pas de profils V2 (version=" + version + ", apprenants=" + n
                    + "). Ses résultats ont été calculés avec l'ancienne version ou pas encore calculés. Lancer l'instance"
                    + " de test : cd ocr-ai-service && .venv\\Scripts\\python -m scripts.engagement_it_server");
        }
        return body;
    }

    @Test
    @Order(1)
    void profilesAreRelayedWithNamesAndSourceSeparation() throws Exception {
        JsonNode body = requireV2Profiles();
        assertEquals(2, body.path("version").asInt());
        assertTrue(body.path("apprenants").size() > 0);
        assertTrue(body.has("donnees_reelles") && body.has("par_source"));
        for (JsonNode l : body.path("apprenants")) {
            assertTrue(l.hasNonNull("user_name"), "nom ajouté par Spring");
            assertTrue(l.path("statut").asText().matches("confirme|provisoire|ambigu"));
            assertTrue(body.path("preuves").has(l.path("profil").asText()), "chaque profil a sa preuve");
        }
        // le nom réel vient de la base (simulée ici), la démonstration garde son libellé « Démo n° … »
        boolean found = false;
        for (JsonNode l : body.path("apprenants")) {
            if (l.path("user_id").asLong() == 10000L) {
                assertEquals("Employé Test", l.path("user_name").asText());
                found = true;
            }
            if (l.path("user_id").asLong() >= 900_001L) {
                assertTrue(l.path("user_name").asText().startsWith("Démo n° "));
            }
        }
        assertTrue(found || !body.path("donnees_reelles").asBoolean());
    }

    @Test
    @Order(2)
    void learnerProfileMatchesTheList() throws Exception {
        JsonNode list = requireV2Profiles().path("apprenants");
        JsonNode first = list.get(0);
        JsonNode one = json(mvc.perform(get("/api/engagement/users/" + first.path("user_id").asLong() + "/profil")).andReturn());
        assertEquals(first.path("profil").asText(), one.path("profil").asText());
        assertEquals(first.path("statut").asText(), one.path("statut").asText());
        assertTrue(one.hasNonNull("preuve"));
    }

    @Test
    @Order(3)
    void unknownLearnerGives404WithPythonMessage() {
        ResponseStatusException ex = assertThrows(ResponseStatusException.class,
                () -> controller.userProfile(123456789L));
        assertEquals(404, ex.getStatusCode().value());
        assertTrue(ex.getReason() != null && ex.getReason().contains("Pas de profil"));
    }

    @Test
    @Order(4)
    void pythonDownGives503() {
        ReflectionTestUtils.setField(controller, "aiServiceUrl", "http://127.0.0.1:1/api/v1");
        ResponseStatusException ex = assertThrows(ResponseStatusException.class, controller::profiles);
        assertEquals(503, ex.getStatusCode().value());
    }

    @Test
    @Order(5)
    void retrainRejectsUnknownSource() {
        ResponseStatusException ex = assertThrows(ResponseStatusException.class, () -> controller.train("autre"));
        assertEquals(400, ex.getStatusCode().value());
    }

    /**
     * Bouton « Recalculer » : POST /train (source simulation, sans MySQL), puis attente de la fin du calcul.
     * Ce test REMPLACE les résultats du service visé : en dernier, et jamais contre le service de la plateforme
     * (port 8001) sans ENGAGEMENT_IT_ALLOW_PLATFORM=1.
     */
    @Test
    @Order(6)
    void retrainButtonRecomputesProfiles() throws Exception {
        Assumptions.assumeTrue("1".equals(System.getenv("ENGAGEMENT_IT_TRAIN")), "test long : ENGAGEMENT_IT_TRAIN=1");
        Assumptions.assumeTrue(!PY.contains(":8001/") || "1".equals(System.getenv("ENGAGEMENT_IT_ALLOW_PLATFORM")),
                "refusé : ce test remplacerait les résultats de la plateforme (" + PY + ") par une simulation ;"
                        + " utiliser l'instance de test (port 8011) ou ENGAGEMENT_IT_ALLOW_PLATFORM=1");
        JsonNode started = json(mvc.perform(post("/api/engagement/train").param("source", "simulation")).andReturn());
        assertTrue(started.hasNonNull("statut"));
        JsonNode summary = null;
        for (int i = 0; i < 180; i++) {                       // jusqu'à 6 minutes
            Thread.sleep(2000);
            summary = json(mvc.perform(get("/api/engagement/summary")).andReturn());
            if (!summary.path("entrainement_en_cours").asBoolean()) {
                break;
            }
        }
        assertNotNull(summary);
        assertFalse(summary.path("entrainement_en_cours").asBoolean(), "calcul terminé");
        assertEquals("simulation", summary.path("source").asText());
        JsonNode body = json(mvc.perform(get("/api/engagement/profiles")).andReturn());
        assertFalse(body.path("donnees_reelles").asBoolean(), "simulation jamais présentée comme réelle");
        assertTrue(body.path("par_source").has("simulation"));
    }

    /**
     * Diagnostic (ajouté par Eya) : affiche la réponse brute de /api/engagement/profiles. Aucune assertion : il
     * réussit toujours et n'est PAS une vérification fonctionnelle. En premier (@Order(0)) : il montre l'état du
     * service tel que le voient les tests en lecture, avant tout recalcul.
     */
    @Test
    @Order(0)
    void debugPythonProfilesResponse() throws Exception {
        MvcResult result = mvc.perform(
                get("/api/engagement/profiles")
        ).andReturn();

        System.out.println("\n========== PYTHON PROFILES RESPONSE ==========");
        System.out.println(result.getResponse().getStatus());
        System.out.println(result.getResponse().getContentAsString());
        System.out.println("==============================================\n");
    }
}
