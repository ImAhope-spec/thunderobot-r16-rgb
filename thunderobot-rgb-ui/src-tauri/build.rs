fn main() {
    let manifest = tauri_build::AppManifest::new().commands(&[
        "apply_rgb",
        "load_state",
        "load_profiles",
        "save_profiles",
        "get_service_status",
        "restart_service",
    ]);
    tauri_build::try_build(tauri_build::Attributes::new().app_manifest(manifest)).unwrap();
}
