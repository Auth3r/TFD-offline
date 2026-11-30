"""Public wire constants recovered from the exact local client build.

The XOR table is static protocol obfuscation, not a platform/account credential.
Native factory 0x143be13d0 points to 30 bytes at 0x14a0aae50.
"""
CATALOG_SHA256='a601a30da965e1b0e7826ba52b957173f47ab41bb29273611cbc4c4ca95ce316'
M1_XOR_KEY=bytes.fromhex('2140235466644b65794b6a684b6a795369684c68774a736a4a6a6824255e')

# Historical wire/capture identity remains separate from the target executable.
CLIENT_SHA256='a601a30da965e1b0e7826ba52b957173f47ab41bb29273611cbc4c4ca95ce316'
TARGET_CLIENT_SHA256='59784c80eb90f47e13e72469a293d2fc9ff3d3e5c309e1896c838060f62ac896'
TARGET_CLIENT_REVISION='773919'
OFFLINE_REVISION='20261130-773919-entry-candidate'


# The packaged build replaces this mapping with hashes of the compiled inputs.
# Source files and bridge scripts are deliberately absent from the onefile EXE.
COMPILED_SOURCE_HASHES = {}
RUNTIME_SOURCE_FILES = (
    'client_state_migration.py','grappling_actions.py',
    'multiplayer_state.py','multiplayer_transport.py','multiplayer_profiles.py','multiplayer_coordinator.py',
    'multiplayer_social.py','multiplayer_runtime.py','multiplayer_config.py','multiplayer_host.py','multiplayer_ui.py','multiplayer_identity.py',
    'multiplayer_native.py','multiplayer_travel.py','multiplayer_matching.py',
    'multiplayer_rpc.py','multiplayer_relay.py','multiplayer_game_client.py','multiplayer_gameplay.py','multiplayer_owned.py','multiplayer_loot.py','multiplayer_vessel.py',
    'world_snapshot.py','tools/launcher_multiplayer_social_bridge.js','tools/launcher_multiplayer_profile_bridge.js','tools/launcher_multiplayer_room_bridge.js','tools/launcher_multiplayer_matching_bridge.js',
    'cinematic_replay.py','risk_loadouts.py','rotation_shop.py',
    'session_rpc.py','session_rpc_schemas.py','tools/launcher_rotation_shop_bridge.js',
    'runtime_event_log.py','tools/launcher_event_router.js',
    'launcher_diagnostics.py','initial_profile.py','tools/launcher_progress_bridge.js',
    'tools/launcher_initialization_observer.js','tools/launcher_creation_trace.js',
    'release_integrity.py','resource_protection.py','app_paths.py','client_entry.py','native_guard.py',
    'launcher.py','launcher_access.py','launcher_ui.py','launcher_video.py','launcher_branding.py','connection_diagnostics.py',
    'wire_schemas.py','lobby_appearance.py','tools/launcher_field_loot_bridge.js',
    'challenge_progress.py','battle_pass_rewards.py','battle_pass_purchase.py','battle_pass_benefits.py',
    'storage.py','observed_rpc.py','local_settings.py','tools/probe_standalone.py',
    'switching.py','interaction_modules.py','interactions.py','tools/launcher_wheel_bridge.js',
    'weapon_progress.py','gm_safety.py','request_performance.py',
    'equipment_selection.py','tools/launcher_selection_bridge.js','tools/launcher_inventory_bridge.js',
    'inventory_transactions.py','equipment_rewards.py','weapon_quality.py','session_inventory.py','shop_rewards.py','tools/launcher_shop_bridge.js',
    'launcher_licensing.py','local_licensing.py','device_identity.py','launcher_bug_reports.py','crash_diagnostics.py',
    'tools/launcher_exception_observer.js',
    'runtime_content.py', 'content_local.py', 'content_sealed.py', 'client_localization.py',
    'gm_bulk.py','rune_transplant.py','command_rewards.py','quest_actions.py','quest_action_schemas.py',
    'assets/interaction-schemas.json', 'quest_advanced_rewards.py',
    'gm_core_extensions.py', 'gm_season_extensions.py', 'gm_season_editor.py',
    'gm_service.py', 'gm_tool.py', 'gm_images.py', 'save_migration.py', 'save_migration_ui.py', 'launcher_accounts.py', 'custom_affixes.py', 'affix_editor.py', 'gm_affix_extensions.py', 'gm_labels_zh.py',
    'field_loot.py', 'field_loot_delivery.py', 'monster_loot.py', 'infiltration_operations.py',
    'sqlite_diagnostics.py', 'interaction_cosmetics.py',
    'launcher_runtime.py', 'login_server.py', 'world_compat_773919.py', 'trial_cycles.py',
    'player_feedback_actions.py', 'tools/launcher_instance_bridge.js',
    'tools/launcher_session_bridge.js', 'tools/launcher_name_display_bridge.js', 'feedback_actions.py',
    'account_feedback_actions.py', 'attendance_progress.py', 'interaction_presets.py', 'event_dice_actions.py',
    'instance_matching.py','instance_catalog.py','instance_queries.py','instance_rotation.py','quest_flags.py',
    'character_dismissal.py','gm_inventory.py','gm_customization.py',
    'tools/launcher_field_boss_bridge.js','tools/launcher_fortress_bridge.js','tools/launcher_fortress_core_bridge.js',
    'tools/launcher_wallcrasher_mode_bridge.js',
    'tools/launcher_gameplay_observer.js','rune_recommendation.py','housing_social.py',
    'support_items.py','interaction_research.py','network_expansion_schemas.py',
    'event_promotions.py','ancestor_reroll.py','mailbox_actions.py','housing.py',
    'tools/launcher_bridge.js', 'tools/launcher_title_creation_bridge.js',
    'mission_wave_actions.py', 'time_trial_actions.py', 'network_expansion.py',
    'monster_experience.py', 'profile_progress.py', 'instance_history.py', 'focus_rewards.py',
    'arche_progress.py', 'arche_tuning.py', 'captured_schemas.py',
    'mission_settlement.py', 'instance_completion.py', 'interaction_cores.py', 'package_opening.py',
    'period_rewards.py', 'tools/launcher_period_rewards_bridge.js',
    'tools/launcher_difficulty_bridge.js', 'tools/launcher_monet_bridge.js',
    'tools/launcher_luna_bridge.js',
    'tools/launcher_weapon_paint_bridge.js',
    'interaction_inventory.py', 'tools/launcher_instance_query_bridge.js',
    'field_location.py', 'mission_protocol.py', 'global_event_rewards.py', 'tools/launcher_mission_bridge.js', 'tools/launcher_outpost_marker_bridge.js',
    'void_vessel_rewards.py', 'void_vessel_delivery.py', 'tools/launcher_void_vessel_bridge.js',
)


def runtime_revision_event(root=None):
    """Collect optional identity diagnostics without requiring loose source files."""
    if COMPILED_SOURCE_HASHES:
        return {'event': 'offline_runtime_revision', 'revision': OFFLINE_REVISION,
                'source_hashes': dict(COMPILED_SOURCE_HASHES),
                'hash_origin': 'compiled_inputs'}
    import hashlib
    from pathlib import Path
    folder = Path(root) if root is not None else Path(__file__).resolve().parent
    hashes, unavailable = {}, []
    for name in RUNTIME_SOURCE_FILES:
        try:
            hashes[name] = hashlib.sha256((folder / name).read_bytes()).hexdigest()
        except OSError:
            # Revision logging must not prevent starting an otherwise valid game.
            unavailable.append(name)
    return {'event': 'offline_runtime_revision', 'revision': OFFLINE_REVISION,
            'source_hashes': hashes, 'hash_origin': 'source_files',
            'unavailable_sources': unavailable}
