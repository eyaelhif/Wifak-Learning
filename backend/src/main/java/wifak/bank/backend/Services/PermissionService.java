package wifak.bank.backend.Services;

import lombok.RequiredArgsConstructor;
import org.springframework.stereotype.Service;
import wifak.bank.backend.Dtos.Permission.CreatePermissionRequest;
import wifak.bank.backend.Dtos.Permission.PermissionResponseDto;
import wifak.bank.backend.Dtos.Permission.UpdatePermissionRequest;
import wifak.bank.backend.Repositories.PermissionRepository;
import wifak.bank.backend.entities.Permission;

import java.util.List;


@Service
@RequiredArgsConstructor
public class PermissionService {

    private final PermissionRepository permissionRepository;

    /** Permissions du catalogue officiel, dans l'ordre du catalogue. */
    public List<PermissionResponseDto> getAllPermissions() {
        List<String> catalog = new java.util.ArrayList<>(
                wifak.bank.backend.Config.AuthorizationDataInitializer.DEFAULT_PERMISSIONS.keySet());
        return permissionRepository.findAll()
                .stream()
                .filter(p -> catalog.contains(p.getName()))
                .sorted(java.util.Comparator.comparingInt((Permission p) -> catalog.indexOf(p.getName())))
                .map(this::mapToResponse)
                .toList();
    }

    public PermissionResponseDto getPermissionById(Long id) {
        Permission permission = permissionRepository.findById(id)
                .orElseThrow(() -> new RuntimeException("Permission introuvable (id : " + id + ")"));

        return mapToResponse(permission);
    }


    public PermissionResponseDto createPermission(CreatePermissionRequest request) {
        if (permissionRepository.existsByName(request.getName())) {
            throw new RuntimeException("Une permission existe déjà avec le nom : " + request.getName());
        }

        Permission permission = Permission.builder()
                .name(request.getName())
                .description(request.getDescription())
                .build();

        return mapToResponse(permissionRepository.save(permission));
    }

    public PermissionResponseDto updatePermission(Long id, UpdatePermissionRequest request) {
        Permission permission = permissionRepository.findById(id)
                .orElseThrow(() -> new RuntimeException("Permission introuvable (id : " + id + ")"));

        permissionRepository.findByName(request.getName())
                .filter(existingPermission -> !existingPermission.getId().equals(id))
                .ifPresent(existingPermission -> {
                    throw new RuntimeException("Une permission existe déjà avec le nom : " + request.getName());
                });

        permission.setName(request.getName());
        permission.setDescription(request.getDescription());

        return mapToResponse(permissionRepository.save(permission));
    }


    public void deletePermission(Long id) {
        if (!permissionRepository.existsById(id)) {
            throw new RuntimeException("Permission introuvable (id : " + id + ")");
        }

        permissionRepository.deleteById(id);
    }

    private PermissionResponseDto mapToResponse(Permission permission) {
        return new PermissionResponseDto(
                permission.getId(),
                permission.getName(),
                permission.getDescription()
        );
    }
}