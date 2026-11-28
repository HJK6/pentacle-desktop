# Desktop import

Source: `1947f148add589aec3ec563973adfae0958401de`, including desktop wave 1 (PR 789), lane-read fixes (PRs 756, 757, 777 and 785), and web-gate fixture environment scrub (PR 741, `2cf9cfe2`). The daemon pin is the independently reported serving commit `e1fe850750d62dacd25a1bb11a717b1742feff9a`; C2 daemon-side fixture isolation is absent at that pin. Desktop-gate's own isolation (isolated HOME and runtime directory, asserted at `desktop-gate.test.cjs`) covers desktop fixtures on hosted runners.

## Mapping

- `test/fixtures/model_library.cjs` → `test/fixtures/model_library.cjs`

- `lib/forge_routes.cjs` → `lib/forge_routes.cjs`
- `renderer/next/dashboard_choices.js` → `renderer/next/dashboard_choices.js`
- `renderer/next/dashboard_home.js` → `renderer/next/dashboard_home.js`
- `renderer/next/forge-embed-entry.js` → `renderer/next/forge-embed-entry.js`
- `renderer/next/forge-embed.html` → `renderer/next/forge-embed.html`
- `renderer/next/forge_catalog.js` → `renderer/next/forge_catalog.js`
- `renderer/next/forge_details.js` → `renderer/next/forge_details.js`
- `renderer/next/forge_label.js` → `renderer/next/forge_label.js`
- `renderer/next/forge_location.js` → `renderer/next/forge_location.js`
- `renderer/next/forge_model.js` → `renderer/next/forge_model.js`
- `renderer/next/forge_viewer.js` → `renderer/next/forge_viewer.js`
- `test/next_forge_controls.test.js` → `test/next_forge_controls.test.js`
- `test/next_forge_details.test.js` → `test/next_forge_details.test.js`
- `test/next_forge_home.test.js` → `test/next_forge_home.test.js`
- `test/next_forge_layout.test.js` → `test/next_forge_layout.test.js`
- `test/next_forge_refresh.test.js` → `test/next_forge_refresh.test.js`
- `test/next_forge_routes.test.js` → `test/next_forge_routes.test.js`
- `test/desktop_version_states.test.js` → `test/desktop_version_states.test.js`

- `config-loader.js` → `config-loader.js`
- `lib/design_frame.cjs` → `lib/design_frame.cjs`
- `lib/design_library.cjs` → `lib/design_library.cjs`
- `lib/design_prepare.cjs` → `lib/design_prepare.cjs`
- `lib/design_record.cjs` → `lib/design_record.cjs`
- `lib/design_routes.cjs` → `lib/design_routes.cjs`
- `lib/model_drop.schema.json` → `lib/model_drop.schema.json`
- `lib/model_library.cjs` → `lib/model_library.cjs`
- `lib/model_mesh.cjs` → `lib/model_mesh.cjs`
- `lib/model_picture.cjs` → `lib/model_picture.cjs`
- `main/asset_ipc_bridge.js` → `main/asset_ipc_bridge.js`
- `main/assistant_role_guard.js` → `main/assistant_role_guard.js`
- `main/blob_fetch_reply.js` → `main/blob_fetch_reply.js`
- `main/cc_handlers.js` → `main/cc_handlers.js`
- `main/chat_stream_client.js` → `main/chat_stream_client.js`
- `main/chat_stream_request_queue.js` → `main/chat_stream_request_queue.js`
- `main/execution_host.js` → `main/execution_host.js`
- `main/limits_contract.js` → `main/limits_contract.js`
- `main/mic-url.js` → `main/mic-url.js`
- `main/mic_request.js` → `main/mic_request.js`
- `main/notification_ipc_bridge.js` → `main/notification_ipc_bridge.js`
- `main/perf_telemetry.js` → `main/perf_telemetry.js`
- `main/runtime_paths.js` → `main/runtime_paths.js`
- `main/schedule_ipc_bridge.js` → `main/schedule_ipc_bridge.js`
- `main/schedule_projection.js` → `main/schedule_projection.js`
- `main/terminal_adapter.js` → `main/terminal_adapter.js`
- `main/voice_answers_meta.js` → `main/voice_answers_meta.js`
- `package-lock.json` → `package-lock.json`
- `package.json` → `package.json`
- `pentacle-chat-core/.gitignore` → `pentacle-chat-core/.gitignore`
- `pentacle-chat-core/LICENSE` → `pentacle-chat-core/LICENSE`
- `pentacle-chat-core/README.md` → `pentacle-chat-core/README.md`
- `pentacle-chat-core/lane_hues.json` → `pentacle-chat-core/lane_hues.json`
- `pentacle-chat-core/lane_icons.json` → `pentacle-chat-core/lane_icons.json`
- `pentacle-chat-core/package.json` → `pentacle-chat-core/package.json`
- `pentacle-chat-core/src/index.ts` → `pentacle-chat-core/src/index.ts`
- `pentacle-chat-core/src/services/daemonUpdates.ts` → `pentacle-chat-core/src/services/daemonUpdates.ts`
- `pentacle-chat-core/src/services/dashboardLinks.ts` → `pentacle-chat-core/src/services/dashboardLinks.ts`
- `pentacle-chat-core/src/services/hostConfig.ts` → `pentacle-chat-core/src/services/hostConfig.ts`
- `pentacle-chat-core/src/services/markdown.ts` → `pentacle-chat-core/src/services/markdown.ts`
- `pentacle-chat-core/src/services/optimisticMatch.ts` → `pentacle-chat-core/src/services/optimisticMatch.ts`
- `pentacle-chat-core/src/services/pentacleChatModel.ts` → `pentacle-chat-core/src/services/pentacleChatModel.ts`
- `pentacle-chat-core/src/services/pentacleEventBuckets.ts` → `pentacle-chat-core/src/services/pentacleEventBuckets.ts`
- `pentacle-chat-core/src/services/pentacleEventFlowDiagnostics.ts` → `pentacle-chat-core/src/services/pentacleEventFlowDiagnostics.ts`
- `pentacle-chat-core/src/services/pentacleEventInterpreter.ts` → `pentacle-chat-core/src/services/pentacleEventInterpreter.ts`
- `pentacle-chat-core/src/services/pentacleEventUtils.ts` → `pentacle-chat-core/src/services/pentacleEventUtils.ts`
- `pentacle-chat-core/src/services/pentacleHosts.ts` → `pentacle-chat-core/src/services/pentacleHosts.ts`
- `pentacle-chat-core/src/services/pentacleStreamReducer.ts` → `pentacle-chat-core/src/services/pentacleStreamReducer.ts`
- `pentacle-chat-core/src/services/providerWrapper.ts` → `pentacle-chat-core/src/services/providerWrapper.ts`
- `pentacle-chat-core/src/services/questionAnswerFormat.examples.ts` → `pentacle-chat-core/src/services/questionAnswerFormat.examples.ts`
- `pentacle-chat-core/src/services/questionAnswerFormat.ts` → `pentacle-chat-core/src/services/questionAnswerFormat.ts`
- `pentacle-chat-core/src/services/questionPager.ts` → `pentacle-chat-core/src/services/questionPager.ts`
- `pentacle-chat-core/src/services/readableLanes.ts` → `pentacle-chat-core/src/services/readableLanes.ts`
- `pentacle-chat-core/src/services/workLanes.ts` → `pentacle-chat-core/src/services/workLanes.ts`
- `pentacle-chat-core/src/types/pentacle.ts` → `pentacle-chat-core/src/types/pentacle.ts`
- `pentacle-chat-core/src/utils/telemetry.ts` → `pentacle-chat-core/src/utils/telemetry.ts`
- `pentacle-chat-core/src/utils/telemetryEvents.ts` → `pentacle-chat-core/src/utils/telemetryEvents.ts`
- `pentacle-chat-core/tests/fixtures/dashboard_links_v1.json` → `pentacle-chat-core/tests/fixtures/dashboard_links_v1.json`
- `pentacle-chat-core/tests/fixtures/work-lanes-inventory.json` → `pentacle-chat-core/tests/fixtures/work-lanes-inventory.json`
- `pentacle-chat-core/tsconfig.json` → `pentacle-chat-core/tsconfig.json`
- `pentacle-chat-core/tsconfig.test.json` → `pentacle-chat-core/tsconfig.test.json`
- `pentacle.config.example.js` → `pentacle.config.example.js`
- `renderer/assistant_role.js` → `renderer/assistant_role.js`
- `renderer/browser_popouts.js` → `renderer/browser_popouts.js`
- `renderer/chat_events_lazy.js` → `renderer/chat_events_lazy.js`
- `renderer/chat_presentation.js` → `renderer/chat_presentation.js`
- `renderer/chat_stream_connection_state.js` → `renderer/chat_stream_connection_state.js`
- `renderer/chat_ui_state.js` → `renderer/chat_ui_state.js`
- `renderer/durable_question_model.js` → `renderer/durable_question_model.js`
- `renderer/file_downloads.js` → `renderer/file_downloads.js`
- `renderer/host_presentation.js` → `renderer/host_presentation.js`
- `renderer/next/chat_card.js` → `renderer/next/chat_card.js`
- `renderer/next/chat_history.js` → `renderer/next/chat_history.js`
- `renderer/next/chat_list.js` → `renderer/next/chat_list.js`
- `renderer/next/chat_status.js` → `renderer/next/chat_status.js`
- `renderer/next/composer.js` → `renderer/next/composer.js`
- `renderer/next/design-embed-entry.js` → `renderer/next/design-embed-entry.js`
- `renderer/next/design-embed.html` → `renderer/next/design-embed.html`
- `renderer/next/design_board.js` → `renderer/next/design_board.js`
- `renderer/next/design_canvas.js` → `renderer/next/design_canvas.js`
- `renderer/next/design_links.js` → `renderer/next/design_links.js`
- `renderer/next/design_location.js` → `renderer/next/design_location.js`
- `renderer/next/design_viewer.js` → `renderer/next/design_viewer.js`
- `renderer/next/entry.js` → `renderer/next/entry.js`
- `renderer/next/fonts/JetBrainsMono_400Regular.woff2` → `renderer/next/fonts/JetBrainsMono_400Regular.woff2`
- `renderer/next/fonts/Rajdhani_500Medium.woff2` → `renderer/next/fonts/Rajdhani_500Medium.woff2`
- `renderer/next/fonts/Rajdhani_700Bold.woff2` → `renderer/next/fonts/Rajdhani_700Bold.woff2`
- `renderer/next/image_attachments.js` → `renderer/next/image_attachments.js`
- `renderer/next/index.html` → `renderer/next/index.html`
- `renderer/next/lane_links.js` → `renderer/next/lane_links.js`
- `renderer/next/lane_reads.js` → `renderer/next/lane_reads.js`
- `renderer/next/lanes.js` → `renderer/next/lanes.js`
- `renderer/next/layout.js` → `renderer/next/layout.js`
- `renderer/next/limits_view.js` → `renderer/next/limits_view.js`
- `renderer/next/melody.css` → `renderer/next/melody.css`
- `renderer/next/melody_instrument.css` → `renderer/next/melody_instrument.css`
- `renderer/next/melody_instrument.js` → `renderer/next/melody_instrument.js`
- `renderer/next/melody_viewer.js` → `renderer/next/melody_viewer.js`
- `renderer/next/microphone.js` → `renderer/next/microphone.js`
- `renderer/next/model_viewer.js` → `renderer/next/model_viewer.js`
- `renderer/next/new_chat.js` → `renderer/next/new_chat.js`
- `renderer/next/pentacle.png` → `renderer/next/pentacle.png`
- `renderer/next/picture.js` → `renderer/next/picture.js`
- `renderer/next/question_notifications.js` → `renderer/next/question_notifications.js`
- `renderer/next/questions.js` → `renderer/next/questions.js`
- `renderer/next/reading_width.js` → `renderer/next/reading_width.js`
- `renderer/next/scroll_activity.js` → `renderer/next/scroll_activity.js`
- `renderer/next/settings_fields.js` → `renderer/next/settings_fields.js`
- `renderer/next/stage_layout.js` → `renderer/next/stage_layout.js`
- `renderer/next/status_card.js` → `renderer/next/status_card.js`
- `renderer/next/style.css` → `renderer/next/style.css`
- `renderer/next/update_notice.js` → `renderer/next/update_notice.js`
- `renderer/sidebar_filter.js` → `renderer/sidebar_filter.js`
- `renderer/spawn_catalog_loader.js` → `renderer/spawn_catalog_loader.js`
- `renderer/src/chat_core_entry.ts` → `renderer/src/chat_core_entry.ts`
- `renderer/src/chat_harness_telemetry.ts` → `renderer/src/chat_harness_telemetry.ts`
- `renderer/src/chat_reconnect_replay.ts` → `renderer/src/chat_reconnect_replay.ts`
- `renderer/src/chat_reliability_view.ts` → `renderer/src/chat_reliability_view.ts`
- `renderer/src/chat_store_controller.ts` → `renderer/src/chat_store_controller.ts`
- `renderer/src/desktop_harness.ts` → `renderer/src/desktop_harness.ts`
- `renderer/src/shared_transcript_view.ts` → `renderer/src/shared_transcript_view.ts`
- `renderer/src/voice_metadata.ts` → `renderer/src/voice_metadata.ts`
- `renderer/terminal_paste.js` → `renderer/terminal_paste.js`
- `renderer/terminal_view.js` → `renderer/terminal_view.js`
- `renderer/web_cc.js` → `renderer/web_cc.js`
- `renderer/web_voice.js` → `renderer/web_voice.js`
- `renderer/workspace_layout.js` → `renderer/workspace_layout.js`
- `scripts/build-web.js` → `scripts/build-web.js`
- `scripts/run-tests.js` → `scripts/run-tests.js`
- `server/designs.js` → `server/designs.js`
- `server/forge_entitlement.js` → `server/forge_entitlement.js`
- `server/index.js` → `server/index.js`
- `server/melody.js` → `server/melody.js`
- `server/mic_starter.js` → `server/mic_starter.js`
- `server/models.js` → `server/models.js`
- `server/private_dashboards.js` → `server/private_dashboards.js`
- `server/web_build_id.js` → `server/web_build_id.js`
- `server/ws_bridge.js` → `server/ws_bridge.js`
- `test/e2e/lib/chrome_launch.cjs` → `test/e2e/lib/chrome_launch.cjs`
- `test/next_answered_fixture.test.js` → `test/next_answered_fixture.test.js`
- `test/next_chat_history.test.js` → `test/next_chat_history.test.js`
- `test/next_chat_status.test.js` → `test/next_chat_status.test.js`
- `test/next_composer.test.js` → `test/next_composer.test.js`
- `test/next_design_board.test.js` → `test/next_design_board.test.js`
- `test/next_design_link_contract.test.ts` → `test/next_design_link_contract.test.ts`
- `test/next_design_routes.test.js` → `test/next_design_routes.test.js`
- `test/next_design_viewer.test.js` → `test/next_design_viewer.test.js`
- `test/next_e9_moved_placement.test.js` → `test/next_e9_moved_placement.test.js`
- `test/next_e9_offline_dryrun.test.js` → `test/next_e9_offline_dryrun.test.js`
- `test/next_fluid_layout.test.js` → `test/next_fluid_layout.test.js`
- `test/next_fluid_shell.test.js` → `test/next_fluid_shell.test.js`
- `test/next_lane_links.test.js` → `test/next_lane_links.test.js`
- `test/next_lane_reads.test.js` → `test/next_lane_reads.test.js`
- `test/next_lanes.test.js` → `test/next_lanes.test.js`
- `test/next_lanes_e6_e7_audit.test.js` → `test/next_lanes_e6_e7_audit.test.js`
- `test/next_lanes_e6_keyboard.test.js` → `test/next_lanes_e6_keyboard.test.js`
- `test/next_lanes_e6_navigation.test.js` → `test/next_lanes_e6_navigation.test.js`
- `test/next_lanes_event_order.test.js` → `test/next_lanes_event_order.test.js`
- `test/next_lanes_fixture_contract.test.ts` → `test/next_lanes_fixture_contract.test.ts`
- `test/next_lanes_harness_contract.test.js` → `test/next_lanes_harness_contract.test.js`
- `test/next_lanes_harness_goal_match.test.js` → `test/next_lanes_harness_goal_match.test.js`
- `test/next_lanes_revision_contract.test.js` → `test/next_lanes_revision_contract.test.js`
- `test/next_layout.test.js` → `test/next_layout.test.js`
- `test/next_limits_view.test.js` → `test/next_limits_view.test.js`
- `test/next_melody_featured.test.js` → `test/next_melody_featured.test.js`
- `test/next_new_chat.test.js` → `test/next_new_chat.test.js`
- `test/next_picture.test.js` → `test/next_picture.test.js`
- `test/next_picture_entry.test.js` → `test/next_picture_entry.test.js`
- `test/next_picture_transcript.test.ts` → `test/next_picture_transcript.test.ts`
- `test/next_popover_dismiss.test.js` → `test/next_popover_dismiss.test.js`
- `test/next_question_identity.test.js` → `test/next_question_identity.test.js`
- `test/next_question_notifications.test.js` → `test/next_question_notifications.test.js`
- `test/next_questions.test.js` → `test/next_questions.test.js`
- `test/next_questions_coverage.test.js` → `test/next_questions_coverage.test.js`
- `test/next_route.test.js` → `test/next_route.test.js`
- `test/next_settings.test.js` → `test/next_settings.test.js`
- `test/next_status.test.js` → `test/next_status.test.js`
- `test/next_terminal_teardown.test.js` → `test/next_terminal_teardown.test.js`
- `test/next_theme.test.js` → `test/next_theme.test.js`
- `test/next_update_notice.test.js` → `test/next_update_notice.test.js`
- `test/web_auth.test.js` → `test/web_auth.test.js`
- `test/web_build_id.test.js` → `test/web_build_id.test.js`
- `test/web_bundle.test.js` → `test/web_bundle.test.js`
- `test/web_gate_chrome_flags.test.js` → `test/web_gate_chrome_flags.test.js`
- `test/web_host_identity_browser.cjs` → `test/web_host_identity_browser.cjs`
- `test/web_hosted_mode.test.js` → `test/web_hosted_mode.test.js`
- `test/web_mic_adapter.test.js` → `test/web_mic_adapter.test.js`
- `test/web_server.test.js` → `test/web_server.test.js`
- `test/web_voice.test.js` → `test/web_voice.test.js`
- `test/web_voice_fidelity.test.js` → `test/web_voice_fidelity.test.js`
- `test/web_voice_integration.test.js` → `test/web_voice_integration.test.js`
- `test/web_voice_journey.test.ts` → `test/web_voice_journey.test.ts`
- `test/web_voice_store.test.ts` → `test/web_voice_store.test.ts`

- `test/e2e/lib/cdp.js` → `test/e2e/lib/cdp.js`
- `test/e2e/lib/next_chat_tools_fixture.py` → `test/e2e/lib/next_chat_tools_fixture.py`
- `test/e2e/lib/next_chat_tools_scenarios.js` → `test/e2e/lib/next_chat_tools_scenarios.js`
- `test/e2e/lib/next_design_fixture.cjs` → `test/e2e/lib/next_design_fixture.cjs`
- `test/e2e/lib/next_design_identity_child.cjs` → `test/e2e/lib/next_design_identity_child.cjs`
- `test/e2e/lib/next_design_scenarios.cjs` → `test/e2e/lib/next_design_scenarios.cjs`
- `test/e2e/lib/next_lanes_e6_scenario.js` → `test/e2e/lib/next_lanes_e6_scenario.js`
- `test/e2e/lib/next_lanes_event_order.js` → `test/e2e/lib/next_lanes_event_order.js`
- `test/e2e/lib/next_lanes_fixtures.js` → `test/e2e/lib/next_lanes_fixtures.js`
- `test/e2e/lib/next_lanes_harness.js` → `test/e2e/lib/next_lanes_harness.js`
- `test/e2e/lib/next_lanes_late_scenarios.js` → `test/e2e/lib/next_lanes_late_scenarios.js`
- `test/e2e/lib/next_lanes_phone_scenario.js` → `test/e2e/lib/next_lanes_phone_scenario.js`
- `test/e2e/lib/next_lanes_revision_contract.js` → `test/e2e/lib/next_lanes_revision_contract.js`
- `test/e2e/lib/next_lanes_scenarios.js` → `test/e2e/lib/next_lanes_scenarios.js`
- `test/e2e/lib/next_picture_scenarios.cjs` → `test/e2e/lib/next_picture_scenarios.cjs`
- `test/e2e/lib/next_scenarios.js` → `test/e2e/lib/next_scenarios.js`
- `test/e2e/lib/next_settings_pixels.js` → `test/e2e/lib/next_settings_pixels.js`
- `test/e2e/lib/next_settings_scenarios.js` → `test/e2e/lib/next_settings_scenarios.js`
- `test/fixtures/next_lanes_answered.json` → `test/fixtures/next_lanes_answered.json`
- `test/fixtures/next_lanes_live_redacted.json` → `test/fixtures/next_lanes_live_redacted.json`
- `test/fixtures/next_question_notification.json` → `test/fixtures/next_question_notification.json`

- `test/web_cc.test.js` → `test/web_cc.test.js`
- `test/web_auth_tailscale.test.js` → `test/web_auth_tailscale.test.js`

- `scripts/lib/test-runner.js` → `scripts/lib/test-runner.js`
- `scripts/lib/test-case-reporter.js` → `scripts/lib/test-case-reporter.js`

- `renderer/next/shell_bridge.js` → `renderer/next/shell_bridge.js`
- `test/next_shell_bridge.test.js` → `test/next_shell_bridge.test.js`
- `test/e2e/lib/next_shell_bridge_scenario.js` → `test/e2e/lib/next_shell_bridge_scenario.js`

- `test/e2e/lib/closed_chat_scenario.js` → `test/e2e/lib/closed_chat_scenario.js`
- `renderer/chat_v3.css` → `renderer/chat_v3.css`

## Adaptations and omissions

- Host adaptation: direct startup requires desktop private config and validates it before listening; root redirects to the new web and legacy routes are refused. The host exposes the same validator for upgrade put-back.
- The copied host defaults to an ephemeral listener until desktop configuration supplies its port, updates its usage text, shortens the startup log, removes the legacy root-to-web.html mapping and its unavailable-page response, and rewords the prefix comment. The package drops the legacy `web`, `prestart`, `postinstall`, `build:renderer`, and `cosmic` scripts.
- Package and lock wiring omit unused dependencies and retain the copied build and unit-test tool versions.
- Build wiring is limited to next. Metadata reads the range literal from the copied desktop bridge and fails closed if it is missing.
- The copied health metadata reader reports the built desktop client range independently of optional daemon schema; absent schema remains null.
- `test/web_cc.test.js` uses synthetic host identifiers. `test/web_auth_tailscale.test.js` computes boundary inputs from the RFC 6598 shared address space prefix, held as `RFC6598_PREFIX`, and the published tailnet IPv6 prefix, held as `TAILNET_IPV6_PREFIX`; synthetic values were checked locally against fleet device addresses. The focused server-free predicate test fails with either boundary deliberately broken and passes on copied code; receipts are `provisional-ipv4-boundary-red.log`, `provisional-ipv6-boundary-red.log` and `provisional-dual-boundary-green.log` in the lane evidence directory. Full hosted test execution is pending.
- The copied design, routing and authentication tests compute synthetic private-boundary inputs from the public prefix constants or use documentation addresses; none of the checked values matches a fleet device.
- The browser-policy unit test audits the desktop gate instead of the legacy harness inventory; the shared Chrome helper controls remain.
- CI and desktop gate are draft integration work; RED patch remains outside the candidate for a disposable hosted branch.

## Known limitation

The web store uses the source chat-core fetched-events reducer without latest-window gap metadata. A separate follow-up will add the metadata and update the chat-core pin after the mobile fix merges; this import preserves source identity.


The bounded fixture-rule exception is `test/web_auth_tailscale.test.js`, constant `RFC6598_PREFIX`. The permitted public IPv6 prefix constant `TAILNET_IPV6_PREFIX` appears in `test/web_auth_tailscale.test.js`, `test/web_auth.test.js`, `test/next_route.test.js`, `test/next_design_routes.test.js` and `test/e2e/lib/next_design_scenarios.cjs`.

The desktop-owned public residue guard is the verified fleet guard (SHA-256 `6816589b7e3f41c0a411215a9e55581c7bede0079cb69cc7b20219fa4e34891c`); its fixture allowlist admits only the named test file, and the lead must verify the single expected rule hit before relay.

Chat-core’s own tests are not imported; they run in the chat-core home at the source tree. Two fixture inputs referenced by the copied desktop tests are retained.

Source chat-core tree: `8507f2ad31224243a37a64fa180351627ea46c3d`; projected desktop tree after the documented test exclusion: `b58962c37241b617c4d314d9e090cfe4d131db78`.

Test support inputs: `test/e2e/lib/closed_chat_scenario.js` retains the fixture-request helper used by copied next tests; `renderer/chat_v3.css` supplies the copied voice-fidelity tests.

## Not imported: legacy-only unit tests

These source tests stay in pentacle with their legacy code; none asserts routes, authentication, or configuration behavior of the copied host.

- `test/web_gate_daemon_log_tail.test.js` — legacy-only dependency: `test/e2e/lib/daemon_log_tail`.
- `test/web_gate_selection.test.js` — legacy-only dependency: `test/e2e/web_gate.js`.
- `test/web_runtime_directory.test.js` — legacy-only dependency: `test/e2e/lib/runtime_directory`.
- `test/web_voice_reload_diagnostics.test.js` — legacy-only dependency: `test/e2e/lib/web_voice_reload_scenario.js`.
- `test/web_voice_scenario.test.js` — legacy-only dependency: `test/e2e/lib/web_voice_scenario`.
- `test/web_manifest_icons.test.js` — legacy-only dependency: `renderer/index.html`.
- `test/web_send_recovery_resync.test.js` — legacy-only dependency: `renderer/app.js`.
- `test/web_update_available.test.js` — legacy-only dependency: `renderer/app.js`.

The next-only build test replaces assertions about the removed legacy bundle with entry-asset and metadata checks. The copied voice-integration test retains all shared host/client checks; its legacy-composer-only case stays with the source test.

The identity-host test expects the authorized root redirect to the new web while retaining its identity-rejection assertions.

The desktop gate compares the observed welcome range with the desktop build range as well as checking the connected seeded snapshot. The build range is read from the copied wave-1 bridge literal.

The Forge route test computes a synthetic identity from the public tailnet IPv6 prefix `TAILNET_IPV6_PREFIX` and the previously non-collision-checked offset; its host journey runs only in hosted CI. The fixture model library is imported for the Forge unit tests. Hosted unit and gate jobs isolate both HOME and the runtime record directory; the gate rejects an absent, aliased or misplaced runtime directory.
