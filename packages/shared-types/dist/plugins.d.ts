/** Observational metadata: persisted selection never proves executor liveness. */
export type PluginVersionState = 'draft' | 'tested' | 'approved' | 'quarantined' | 'retired';
export type PluginDeploymentState = 'active' | 'degraded' | 'disabled' | 'recovering';
export interface PluginAssessment {
    status: 'passed' | 'failed';
    created_at: string;
    verification_codes: string[];
}
export interface PluginReviewCapability {
    requirement_id: string;
    capability: string;
    operation: string;
    required: boolean;
    unavailable_at_install: string;
    unavailable_at_runtime: string;
}
export interface PluginReviewProvider {
    requirement_id: string;
    provider_binding_id: string;
    provider_api_version: string;
}
export interface PluginReviewPolicy {
    temperature_unit: string;
    temperature_valid_min: number;
    temperature_valid_max: number;
    sampling_min_interval_ms: number;
    freshness_ttl_ms: number;
    read_timeout_ms: number;
    temperature_threshold: number;
    comparison: string;
    actuation_min_interval_ms: number;
    actuation_timeout_ms: number;
    confirmation_required: boolean;
    safe_state_timeout_ms: number;
    safe_state_requirement_id: string;
    safe_state_operation: string;
    safe_state_on: boolean;
}
export interface PluginReviewEvidence {
    status: 'passed' | 'failed';
    condition: string;
    policy_origin: string;
    package_sha256: string;
    provider_binding_sha256: string;
    suite_sha256: string;
    pluginspec_sha256: string;
    backend_sha256: string;
    artifact_sha256: string;
}
export interface PluginReview {
    capabilities: PluginReviewCapability[];
    providers: PluginReviewProvider[];
    policy: PluginReviewPolicy;
    widget_types: string[];
    state_fields: string[];
    required_scenario_families: string[];
    oracle_contract_version: string;
    exposed_actions: [];
    evidence: PluginReviewEvidence;
}
export interface PluginVersion {
    version: string;
    state: PluginVersionState;
    revision: number;
    last_reason: string;
    assessment: PluginAssessment | null;
    review?: PluginReview | null;
}
export interface PluginDeployment {
    state: PluginDeploymentState;
    revision: number;
    active_version: string | null;
    previous_version: string | null;
    last_reason: string;
}
export interface CatalogPackage {
    package_id: string;
    versions: PluginVersion[];
    deployment: PluginDeployment | null;
}
export interface PluginCatalog {
    status: 'ok';
    code: 'catalog-read';
    message: string;
    host_availability: 'not-observed';
    packages: CatalogPackage[];
}
export interface PluginCatalogError {
    status: 'error';
    code: string;
    message: string;
    host_availability: 'not-observed';
    packages: [];
}
export type ActionPackageParam = {
    name: string;
    type: 'integer';
    min: number;
    max: number;
    default: number;
} | {
    name: string;
    type: 'boolean';
    default: boolean;
};
export interface ActionPackageAction {
    action_id: string;
    label: string;
    params: ActionPackageParam[];
}
/** Visão do host sobre o circuito: led_on null = escrita não confirmada. */
export interface ActionPackageCircuit {
    kind: 'fake' | 'gpio';
    pin: string;
    board_pin: number;
    led_on: boolean | null;
}
/** Passo real registrado pelo host em cada evento (clique, despertar, reset). */
export interface ActionPackageTraceStep {
    step: 'trigger' | 'host-check' | 'sandbox' | 'request' | 'broker' | 'gpio' | 'result' | 'safe-state';
    [field: string]: unknown;
}
export interface ActionPackageSnapshot {
    status: 'ok' | 'error';
    code?: string;
    message?: string;
    event_seq: number;
    trace: ActionPackageTraceStep[];
    plugin_id: string;
    plugin_version: string;
    package_sha256: string;
    state: Record<string, boolean | number>;
    fault: string | null;
    actions: ActionPackageAction[];
    circuit: ActionPackageCircuit;
}
