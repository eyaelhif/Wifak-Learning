package wifak.bank.backend.entities;

import jakarta.persistence.*;

import java.time.LocalDateTime;

/**
 * Photo de profil d'un utilisateur.
 *
 * Stockée dans une table à part (et non dans `users`) : la liste des
 * utilisateurs, chargée très souvent, ne transporte ainsi jamais les images.
 * L'identifiant est celui de l'utilisateur.
 */
@Entity
@Table(name = "user_avatars")
public class UserAvatar {

    @Id
    private Long userId;

    @Lob
    @Column(nullable = false, columnDefinition = "LONGBLOB")
    private byte[] data;

    @Column(nullable = false, length = 50)
    private String contentType;

    @Column(nullable = false)
    private LocalDateTime updatedAt;

    public Long getUserId() { return userId; }
    public void setUserId(Long userId) { this.userId = userId; }

    public byte[] getData() { return data; }
    public void setData(byte[] data) { this.data = data; }

    public String getContentType() { return contentType; }
    public void setContentType(String contentType) { this.contentType = contentType; }

    public LocalDateTime getUpdatedAt() { return updatedAt; }
    public void setUpdatedAt(LocalDateTime updatedAt) { this.updatedAt = updatedAt; }
}
