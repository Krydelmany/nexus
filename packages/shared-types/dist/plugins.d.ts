/** Observational metadata: persisted selection never proves executor liveness. */
export type PluginVersionState = 'draft' | 'tested' | 'approved' | 'quarantined' | 'retired';
export type PluginDeploymentState = 'active' | 'degraded' | 'disabled' | 'recovering';
export interface PluginAssessment {
    status: 'passed' | 'failed';
    created_at: string;
    verification_codes: string[];
}
export interface PluginVersion {
    version: string;
    state: PluginVersionState;
    revision: number;
    last_reason: string;
    assessment: PluginAssessment | null;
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
