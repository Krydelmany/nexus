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
/**
 * Quem escreveu o código que roda. Sem `run_id`, é o código original do Nexus;
 * com ele, uma versão que uma pessoa aprovou (colada por ela ou escrita pela IA).
 */
export type ActionPackageOrigin = {
    author: 'human';
    model?: null;
    run_id?: string;
    approved_at?: string;
} | {
    author: 'llm';
    model: string | null;
    run_id: string;
    approved_at: string;
};
export interface ActionPackageSnapshot {
    status: 'ok' | 'error';
    code?: string;
    message?: string;
    event_seq: number;
    trace: ActionPackageTraceStep[];
    plugin_id: string;
    plugin_version: string;
    package_sha256: string;
    origin: ActionPackageOrigin;
    state: Record<string, boolean | number>;
    fault: string | null;
    /** Só um plugin manda no LED por vez; os outros não rodam código. */
    owns_led: boolean;
    /** Sinais do host que acordam o plugin (ex.: 'media'). */
    listens_to: string[];
    actions: ActionPackageAction[];
    circuit: ActionPackageCircuit;
}
export type ActionStateField = {
    name: string;
    type: 'boolean';
} | {
    name: string;
    type: 'integer';
    min: number;
    max: number;
};
/** A ficha (ActionSpec) de um plugin do LED: o que o host deixa ele fazer. */
export interface ActionSpecDocument {
    schema_version: string;
    identity: {
        plugin_id: string;
        plugin_version: string;
        title: string;
    };
    exposed_actions: ActionPackageAction[];
    listens_to?: string[];
    state_fields: ActionStateField[];
    limits: {
        min_action_interval_ms: number;
        max_led_on_ms: number;
        event_timeout_ms: number;
        min_wake_ms: number;
        max_wake_ms: number;
    };
}
/** Um plugin que dá para escrever (colando o código ou pedindo à IA). */
export interface ActionContract {
    plugin_id: string;
    title: string;
    /** Tem código original do Nexus para voltar. */
    has_reference: boolean;
    /** 'proposal': nasceu de um pedido em português que uma pessoa aprovou. */
    origin: 'shipped' | 'proposal';
    /** O pedido original, quando nasceu de uma proposta. */
    request: string | null;
    description: string | null;
    scenario_titles: Record<string, string>;
    /** null só para um plugin rodando cujo contrato sumiu. */
    spec: ActionSpecDocument | null;
}
/** Um passo de uma situação de teste, como o host roda no simulador. */
export type ActionScenarioStep = {
    press: string;
    params?: Record<string, number | boolean>;
} | {
    signal: string;
    status: string;
} | {
    advance_ms: number;
} | {
    expect: {
        led_on?: boolean;
        idle?: boolean;
        state?: Record<string, number | boolean>;
    };
};
export interface ActionScenario {
    scenario_id: string;
    steps: ActionScenarioStep[];
}
/** Etapas de um pedido em português até virar um plugin (ainda sem código). */
export type ActionProposalStatus = 'writing' | 'checking' | 'awaiting-human-review' | 'rejected-budget-exhausted' | 'unsupported' | 'aborted-provider-error' | 'approved' | 'rejected-by-human';
export interface ActionProposalSummary {
    proposal_id: string;
    request: string;
    status: ActionProposalStatus;
    created_at: string;
    provider: string | null;
    model: string | null;
    attempts: number;
    tokens_in: number;
    tokens_out: number;
    proposal_sha256: string | null;
    plugin_id: string | null;
    title: string | null;
    summary_pt: string | null;
    unsupported_reason: string | null;
    provider_error: string | null;
    review: {
        decision: 'approved' | 'rejected-by-human';
        decided_at: string;
        by: string;
    } | null;
}
export interface ActionProposal {
    summary_pt: string;
    plugin_spec: ActionSpecDocument;
    spec_sha256: string;
    requirement: string;
    suite: {
        suite_version: string;
        scenarios: ActionScenario[];
    };
    scenario_titles: Record<string, string>;
}
export interface ActionProposalDetail extends ActionProposalSummary {
    proposal: ActionProposal | null;
    attempt_log: {
        index: number;
        kind: 'creation' | 'repair';
        model: string | null;
        tokens_in: number | null;
        tokens_out: number | null;
        latency_ms: number | null;
        provider_error: string | null;
        issues: {
            code: string;
            path: string;
            message: string;
        }[] | null;
    }[];
}
/** Etapas de uma versão (escrita pela IA ou colada por uma pessoa), do pedido à decisão humana. */
export type ActionCandidateStatus = 'writing' | 'checking' | 'testing' | 'awaiting-human-review' | 'rejected-budget-exhausted' | 'rejected-checks-failed' | 'aborted-provider-error' | 'aborted-host-error' | 'approved' | 'rejected-by-human';
export interface ActionCandidateScenario {
    scenario_id: string;
    status: 'passed' | 'failed' | 'error';
}
export interface ActionCandidateSummary {
    run_id: string;
    plugin_id: string;
    /** 'human' quando a pessoa colou o código. */
    author: 'llm' | 'human';
    status: ActionCandidateStatus;
    created_at: string;
    provider: string | null;
    model: string | null;
    attempts: number;
    tokens_in: number;
    tokens_out: number;
    candidate_sha256: string | null;
    conformance: {
        status: 'passed' | 'failed';
        summary: {
            total: number;
            passed: number;
            failed: number;
        };
        scenarios: ActionCandidateScenario[];
    } | null;
    provider_error: string | null;
    review: {
        decision: 'approved' | 'rejected-by-human';
        decided_at: string;
        by: string;
    } | null;
    active: boolean;
}
export interface ActionCandidateAttempt {
    index: number;
    kind: 'creation' | 'repair' | 'pasted';
    model: string | null;
    tokens_in: number | null;
    tokens_out: number | null;
    latency_ms: number | null;
    source_policy: 'passed' | 'failed' | null;
    provider_error: string | null;
    diagnostic: Record<string, unknown> | null;
}
export interface ActionCandidateDetail extends ActionCandidateSummary {
    code: string | null;
    attempt_log: ActionCandidateAttempt[];
}
