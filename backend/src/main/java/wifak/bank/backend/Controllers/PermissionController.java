package wifak.bank.backend.Controllers;

import wifak.bank.backend.Dtos.Permission.PermissionResponseDto;
import wifak.bank.backend.Services.PermissionService;
import lombok.RequiredArgsConstructor;
import org.springframework.http.ResponseEntity;
import org.springframework.security.access.prepost.PreAuthorize;
import org.springframework.web.bind.annotation.*;

import java.util.List;

@RestController
@RequestMapping("/api/permissions")
@RequiredArgsConstructor
public class PermissionController {

    private final PermissionService permissionService;

    @GetMapping
    @PreAuthorize("hasAnyAuthority('MANAGE_USERS', 'MANAGE_PROFILS')")
    public ResponseEntity<List<PermissionResponseDto>> getAllPermissions() {
        return ResponseEntity.ok(permissionService.getAllPermissions());
    }

    @GetMapping("/{id}")
    @PreAuthorize("hasAnyAuthority('MANAGE_USERS', 'MANAGE_PROFILS')")
    public ResponseEntity<PermissionResponseDto> getPermissionById(@PathVariable Long id) {
        return ResponseEntity.ok(permissionService.getPermissionById(id));
    }

    // Pas de création / modification / suppression : le catalogue des
    // permissions est fixe (voir AuthorizationDataInitializer). On attribue
    // les permissions aux profils via PUT /api/profils/{id}/permissions.
}
