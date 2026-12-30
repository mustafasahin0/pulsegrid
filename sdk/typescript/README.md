# @pulsegrid/sdk@0.1.0

A TypeScript SDK client for the localhost API.

## Usage

First, install the SDK from npm.

```bash
npm install @pulsegrid/sdk --save
```

Next, try it out.


```ts
import {
  Configuration,
  AuthApi,
} from '@pulsegrid/sdk';
import type { MeRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: ApiKeyHeader
    apiKey: "YOUR API KEY",
    // Configure HTTP bearer authorization: bearer_auth
    accessToken: "YOUR BEARER TOKEN",
  });
  const api = new AuthApi(config);

  try {
    const data = await api.me();
    console.log(data);
  } catch (error) {
    console.error(error);
  }
}

// Run the test
example().catch(console.error);
```


## Documentation

### API Endpoints

All URIs are relative to *http://localhost*

| Class | Method | HTTP request | Description
| ----- | ------ | ------------ | -------------
*AuthApi* | [**me**](docs/AuthApi.md#me) | **GET** /api/v1/auth/me | 
*AuthApi* | [**orgs**](docs/AuthApi.md#orgs) | **GET** /api/v1/auth/orgs | 
*CrateApiActionItemsApi* | [**actionItemSummary**](docs/CrateApiActionItemsApi.md#actionitemsummary) | **GET** /api/v1/action-items/summary | 
*CrateApiActionItemsApi* | [**createActionItem**](docs/CrateApiActionItemsApi.md#createactionitem) | **POST** /api/v1/action-items | 
*CrateApiActionItemsApi* | [**deleteActionItem**](docs/CrateApiActionItemsApi.md#deleteactionitem) | **DELETE** /api/v1/action-items/{item_id} | 
*CrateApiActionItemsApi* | [**getActionItem**](docs/CrateApiActionItemsApi.md#getactionitem) | **GET** /api/v1/action-items/{item_id} | 
*CrateApiActionItemsApi* | [**listActionItems**](docs/CrateApiActionItemsApi.md#listactionitems) | **GET** /api/v1/action-items | 
*CrateApiActionItemsApi* | [**listIncidentActionItems**](docs/CrateApiActionItemsApi.md#listincidentactionitems) | **GET** /api/v1/incidents/{incident_id}/action-items | 
*CrateApiActionItemsApi* | [**patchActionItem**](docs/CrateApiActionItemsApi.md#patchactionitem) | **PATCH** /api/v1/action-items/{item_id} | 
*CrateApiAgentTriageApi* | [**getInvestigation**](docs/CrateApiAgentTriageApi.md#getinvestigation) | **GET** /api/v1/agent-investigations/{investigation_id} | 
*CrateApiAgentTriageApi* | [**listIncidentInvestigations**](docs/CrateApiAgentTriageApi.md#listincidentinvestigations) | **GET** /api/v1/incidents/{incident_id}/investigations | 
*CrateApiAgentTriageApi* | [**listInvestigations**](docs/CrateApiAgentTriageApi.md#listinvestigations) | **GET** /api/v1/agent-investigations | 
*CrateApiAgentTriageApi* | [**triggerIncidentInvestigation**](docs/CrateApiAgentTriageApi.md#triggerincidentinvestigation) | **POST** /api/v1/incidents/{incident_id}/investigations | 
*CrateApiAiConfigApi* | [**applyAiConfigDiff**](docs/CrateApiAiConfigApi.md#applyaiconfigdiff) | **POST** /api/v1/ai-config/diffs/{id}/apply | 
*CrateApiAiConfigApi* | [**approveAiCluster**](docs/CrateApiAiConfigApi.md#approveaicluster) | **POST** /api/v1/ai-config/clusters/{id}/approve | 
*CrateApiAiConfigApi* | [**costExplanation**](docs/CrateApiAiConfigApi.md#costexplanation) | **GET** /api/v1/ai-config/explanations/cost | 
*CrateApiAiConfigApi* | [**createAiConfigDiff**](docs/CrateApiAiConfigApi.md#createaiconfigdiff) | **POST** /api/v1/ai-config/diffs | 
*CrateApiAiConfigApi* | [**discardAiCluster**](docs/CrateApiAiConfigApi.md#discardaicluster) | **POST** /api/v1/ai-config/clusters/{id}/discard | 
*CrateApiAiConfigApi* | [**discardAiConfigDiff**](docs/CrateApiAiConfigApi.md#discardaiconfigdiff) | **POST** /api/v1/ai-config/diffs/{id}/discard | 
*CrateApiAiConfigApi* | [**getAiConfigDiff**](docs/CrateApiAiConfigApi.md#getaiconfigdiff) | **GET** /api/v1/ai-config/diffs/{id} | 
*CrateApiAiConfigApi* | [**proposeAiClusters**](docs/CrateApiAiConfigApi.md#proposeaiclusters) | **POST** /api/v1/ai-config/clusters/propose | 
*CrateApiAiConfigApi* | [**sloExplanation**](docs/CrateApiAiConfigApi.md#sloexplanation) | **GET** /api/v1/ai-config/explanations/slo/{slo_id} | 
*CrateApiAiSettingsApi* | [**clearAiByokKey**](docs/CrateApiAiSettingsApi.md#clearaibyokkey) | **DELETE** /api/v1/ai-settings/byok | 
*CrateApiAiSettingsApi* | [**getAiSettings**](docs/CrateApiAiSettingsApi.md#getaisettings) | **GET** /api/v1/ai-settings | 
*CrateApiAiSettingsApi* | [**setAiByokKey**](docs/CrateApiAiSettingsApi.md#setaibyokkey) | **POST** /api/v1/ai-settings/byok | 
*CrateApiAiSettingsApi* | [**updateAiSettings**](docs/CrateApiAiSettingsApi.md#updateaisettings) | **PATCH** /api/v1/ai-settings | 
*CrateApiAlertChannelsApi* | [**createAlertChannel**](docs/CrateApiAlertChannelsApi.md#createalertchannel) | **POST** /api/v1/alert-channels | 
*CrateApiAlertChannelsApi* | [**deleteAlertChannel**](docs/CrateApiAlertChannelsApi.md#deletealertchannel) | **DELETE** /api/v1/alert-channels/{channel_id} | 
*CrateApiAlertChannelsApi* | [**listAlertChannels**](docs/CrateApiAlertChannelsApi.md#listalertchannels) | **GET** /api/v1/alert-channels | 
*CrateApiAlertChannelsApi* | [**listChannelDeliveries**](docs/CrateApiAlertChannelsApi.md#listchanneldeliveries) | **GET** /api/v1/alert-channels/{channel_id}/deliveries | 
*CrateApiAlertChannelsApi* | [**retryNotificationDelivery**](docs/CrateApiAlertChannelsApi.md#retrynotificationdelivery) | **POST** /api/v1/alert-channels/deliveries/{delivery_id}/retry | 
*CrateApiAlertChannelsApi* | [**testAlertChannel**](docs/CrateApiAlertChannelsApi.md#testalertchannel) | **POST** /api/v1/alert-channels/{channel_id}/test | 
*CrateApiAlertChannelsApi* | [**updateAlertChannel**](docs/CrateApiAlertChannelsApi.md#updatealertchannel) | **PATCH** /api/v1/alert-channels/{channel_id} | 
*CrateApiAnalyticsApi* | [**analyticsAlertFatigue**](docs/CrateApiAnalyticsApi.md#analyticsalertfatigue) | **GET** /api/v1/analytics/alert-fatigue | 
*CrateApiAnalyticsApi* | [**analyticsDeadLetterDeliveries**](docs/CrateApiAnalyticsApi.md#analyticsdeadletterdeliveries) | **GET** /api/v1/analytics/deliveries/dead-letter | 
*CrateApiAnalyticsApi* | [**analyticsDeliveryHealth**](docs/CrateApiAnalyticsApi.md#analyticsdeliveryhealth) | **GET** /api/v1/analytics/delivery-health | 
*CrateApiAnalyticsApi* | [**analyticsExportAlertFatigueCsv**](docs/CrateApiAnalyticsApi.md#analyticsexportalertfatiguecsv) | **GET** /api/v1/analytics/alert-fatigue/export.csv | 
*CrateApiAnalyticsApi* | [**analyticsExportDeliveryHealthCsv**](docs/CrateApiAnalyticsApi.md#analyticsexportdeliveryhealthcsv) | **GET** /api/v1/analytics/delivery-health/export.csv | 
*CrateApiAnomaliesApi* | [**acknowledgeAnomalyEvent**](docs/CrateApiAnomaliesApi.md#acknowledgeanomalyevent) | **POST** /api/v1/anomalies/events/{event_id}/ack | 
*CrateApiAnomaliesApi* | [**createAnomalyRule**](docs/CrateApiAnomaliesApi.md#createanomalyrule) | **POST** /api/v1/anomalies/rules | 
*CrateApiAnomaliesApi* | [**deleteAnomalyRule**](docs/CrateApiAnomaliesApi.md#deleteanomalyrule) | **DELETE** /api/v1/anomalies/rules/{rule_id} | 
*CrateApiAnomaliesApi* | [**evaluateMonitor**](docs/CrateApiAnomaliesApi.md#evaluatemonitor) | **POST** /api/v1/anomalies/evaluate/{monitor_id} | 
*CrateApiAnomaliesApi* | [**getAnomalyRule**](docs/CrateApiAnomaliesApi.md#getanomalyrule) | **GET** /api/v1/anomalies/rules/{rule_id} | 
*CrateApiAnomaliesApi* | [**listAnomalyEvents**](docs/CrateApiAnomaliesApi.md#listanomalyevents) | **GET** /api/v1/anomalies/events | 
*CrateApiAnomaliesApi* | [**listAnomalyRules**](docs/CrateApiAnomaliesApi.md#listanomalyrules) | **GET** /api/v1/anomalies/rules | 
*CrateApiAnomaliesApi* | [**listAnomalySuppressionProposals**](docs/CrateApiAnomaliesApi.md#listanomalysuppressionproposals) | **GET** /api/v1/anomalies/suppression-proposals | 
*CrateApiAnomaliesApi* | [**patchAnomalyRule**](docs/CrateApiAnomaliesApi.md#patchanomalyrule) | **PATCH** /api/v1/anomalies/rules/{rule_id} | 
*CrateApiApiKeysApi* | [**createApiKey**](docs/CrateApiApiKeysApi.md#createapikey) | **POST** /api/v1/api-keys | 
*CrateApiApiKeysApi* | [**deleteApiKey**](docs/CrateApiApiKeysApi.md#deleteapikey) | **DELETE** /api/v1/api-keys/{key_id} | 
*CrateApiApiKeysApi* | [**listApiKeys**](docs/CrateApiApiKeysApi.md#listapikeys) | **GET** /api/v1/api-keys | 
*CrateApiAuditApi* | [**listAuditLogs**](docs/CrateApiAuditApi.md#listauditlogs) | **GET** /api/v1/audit-logs | 
*CrateApiAuthApi* | [**acceptInvite**](docs/CrateApiAuthApi.md#acceptinvite) | **POST** /api/v1/auth/accept-invite | 
*CrateApiAuthApi* | [**login**](docs/CrateApiAuthApi.md#login) | **POST** /api/v1/auth/login | 
*CrateApiAuthApi* | [**refresh**](docs/CrateApiAuthApi.md#refresh) | **POST** /api/v1/auth/refresh | 
*CrateApiAuthApi* | [**register**](docs/CrateApiAuthApi.md#register) | **POST** /api/v1/auth/register | 
*CrateApiBillingApi* | [**createCheckout**](docs/CrateApiBillingApi.md#createcheckout) | **POST** /api/v1/billing/checkout | 
*CrateApiBillingApi* | [**createPortalSession**](docs/CrateApiBillingApi.md#createportalsession) | **POST** /api/v1/billing/portal | 
*CrateApiBillingApi* | [**getSubscription**](docs/CrateApiBillingApi.md#getsubscription) | **GET** /api/v1/billing/subscription | 
*CrateApiBillingApi* | [**listPlans**](docs/CrateApiBillingApi.md#listplans) | **GET** /api/v1/billing/plans | 
*CrateApiBillingApi* | [**stripeWebhook**](docs/CrateApiBillingApi.md#stripewebhook) | **POST** /api/v1/billing/webhook | 
*CrateApiBriefingsApi* | [**approveStatusUpdateDraft**](docs/CrateApiBriefingsApi.md#approvestatusupdatedraft) | **POST** /api/v1/incidents/{incident_id}/status-update-drafts/{draft_id}/approve | 
*CrateApiBriefingsApi* | [**createBriefing**](docs/CrateApiBriefingsApi.md#createbriefing) | **POST** /api/v1/briefings | 
*CrateApiBriefingsApi* | [**createStatusUpdateDraft**](docs/CrateApiBriefingsApi.md#createstatusupdatedraft) | **POST** /api/v1/incidents/{incident_id}/status-update-drafts | 
*CrateApiBriefingsApi* | [**deleteBriefing**](docs/CrateApiBriefingsApi.md#deletebriefing) | **DELETE** /api/v1/briefings/{briefing_id} | 
*CrateApiBriefingsApi* | [**draftPostmortem**](docs/CrateApiBriefingsApi.md#draftpostmortem) | **POST** /api/v1/incidents/{incident_id}/postmortem/draft | 
*CrateApiBriefingsApi* | [**generateBriefing**](docs/CrateApiBriefingsApi.md#generatebriefing) | **POST** /api/v1/briefings/{briefing_id}/generate | 
*CrateApiBriefingsApi* | [**getBriefing**](docs/CrateApiBriefingsApi.md#getbriefing) | **GET** /api/v1/briefings/{briefing_id} | 
*CrateApiBriefingsApi* | [**listBriefingRuns**](docs/CrateApiBriefingsApi.md#listbriefingruns) | **GET** /api/v1/briefings/{briefing_id}/runs | 
*CrateApiBriefingsApi* | [**listBriefings**](docs/CrateApiBriefingsApi.md#listbriefings) | **GET** /api/v1/briefings | 
*CrateApiBriefingsApi* | [**listStatusUpdateDrafts**](docs/CrateApiBriefingsApi.md#liststatusupdatedrafts) | **GET** /api/v1/incidents/{incident_id}/status-update-drafts | 
*CrateApiBriefingsApi* | [**patchBriefing**](docs/CrateApiBriefingsApi.md#patchbriefing) | **PATCH** /api/v1/briefings/{briefing_id} | 
*CrateApiBriefingsApi* | [**publishPostmortem**](docs/CrateApiBriefingsApi.md#publishpostmortem) | **POST** /api/v1/incidents/{incident_id}/postmortem/publish | 
*CrateApiBriefingsApi* | [**rejectStatusUpdateDraft**](docs/CrateApiBriefingsApi.md#rejectstatusupdatedraft) | **POST** /api/v1/incidents/{incident_id}/status-update-drafts/{draft_id}/reject | 
*CrateApiCertificatesApi* | [**createCertificate**](docs/CrateApiCertificatesApi.md#createcertificate) | **POST** /api/v1/certificates | 
*CrateApiCertificatesApi* | [**deleteCertificate**](docs/CrateApiCertificatesApi.md#deletecertificate) | **DELETE** /api/v1/certificates/{certificate_id} | 
*CrateApiCertificatesApi* | [**getCertificate**](docs/CrateApiCertificatesApi.md#getcertificate) | **GET** /api/v1/certificates/{certificate_id} | 
*CrateApiCertificatesApi* | [**listCertificateDigest**](docs/CrateApiCertificatesApi.md#listcertificatedigest) | **GET** /api/v1/certificates/digest | 
*CrateApiCertificatesApi* | [**listCertificates**](docs/CrateApiCertificatesApi.md#listcertificates) | **GET** /api/v1/certificates | 
*CrateApiCertificatesApi* | [**listExpiringCertificates**](docs/CrateApiCertificatesApi.md#listexpiringcertificates) | **GET** /api/v1/certificates/expiring | 
*CrateApiCertificatesApi* | [**recordCertificateCheck**](docs/CrateApiCertificatesApi.md#recordcertificatecheck) | **POST** /api/v1/certificates/{certificate_id}/record-check | 
*CrateApiCertificatesApi* | [**updateCertificate**](docs/CrateApiCertificatesApi.md#updatecertificate) | **PATCH** /api/v1/certificates/{certificate_id} | 
*CrateApiChaosDrillsApi* | [**completeDrill**](docs/CrateApiChaosDrillsApi.md#completedrill) | **POST** /api/v1/chaos-drills/{drill_id}/complete | 
*CrateApiChaosDrillsApi* | [**createDrill**](docs/CrateApiChaosDrillsApi.md#createdrill) | **POST** /api/v1/chaos-drills | 
*CrateApiChaosDrillsApi* | [**deleteDrill**](docs/CrateApiChaosDrillsApi.md#deletedrill) | **DELETE** /api/v1/chaos-drills/{drill_id} | 
*CrateApiChaosDrillsApi* | [**drillSummary**](docs/CrateApiChaosDrillsApi.md#drillsummary) | **GET** /api/v1/chaos-drills/summary | 
*CrateApiChaosDrillsApi* | [**getDrill**](docs/CrateApiChaosDrillsApi.md#getdrill) | **GET** /api/v1/chaos-drills/{drill_id} | 
*CrateApiChaosDrillsApi* | [**listDrills**](docs/CrateApiChaosDrillsApi.md#listdrills) | **GET** /api/v1/chaos-drills | 
*CrateApiChaosDrillsApi* | [**startDrill**](docs/CrateApiChaosDrillsApi.md#startdrill) | **POST** /api/v1/chaos-drills/{drill_id}/start | 
*CrateApiChaosDrillsApi* | [**updateDrill**](docs/CrateApiChaosDrillsApi.md#updatedrill) | **PATCH** /api/v1/chaos-drills/{drill_id} | 
*CrateApiConfigAsCodeApi* | [**exportConfig**](docs/CrateApiConfigAsCodeApi.md#exportconfig) | **GET** /api/v1/config/export | 
*CrateApiConfigAsCodeApi* | [**importConfig**](docs/CrateApiConfigAsCodeApi.md#importconfig) | **POST** /api/v1/config/import | 
*CrateApiConfigAsCodeApi* | [**listConfigSnapshots**](docs/CrateApiConfigAsCodeApi.md#listconfigsnapshots) | **GET** /api/v1/config/snapshots | 
*CrateApiCopilotApi* | [**createCopilotCommand**](docs/CrateApiCopilotApi.md#createcopilotcommand) | **POST** /api/v1/copilot/commands | 
*CrateApiCostProfilesApi* | [**createCostProfile**](docs/CrateApiCostProfilesApi.md#createcostprofile) | **POST** /api/v1/cost-profiles | 
*CrateApiCostProfilesApi* | [**deleteCostProfile**](docs/CrateApiCostProfilesApi.md#deletecostprofile) | **DELETE** /api/v1/cost-profiles/{profile_id} | 
*CrateApiCostProfilesApi* | [**downtimeImpact**](docs/CrateApiCostProfilesApi.md#downtimeimpact) | **GET** /api/v1/cost-profiles/impact | 
*CrateApiCostProfilesApi* | [**getCostProfile**](docs/CrateApiCostProfilesApi.md#getcostprofile) | **GET** /api/v1/cost-profiles/{profile_id} | 
*CrateApiCostProfilesApi* | [**listCostProfiles**](docs/CrateApiCostProfilesApi.md#listcostprofiles) | **GET** /api/v1/cost-profiles | 
*CrateApiCostProfilesApi* | [**updateCostProfile**](docs/CrateApiCostProfilesApi.md#updatecostprofile) | **PATCH** /api/v1/cost-profiles/{profile_id} | 
*CrateApiDashboardApi* | [**dashboardStats**](docs/CrateApiDashboardApi.md#dashboardstats) | **GET** /api/v1/dashboard/stats | 
*CrateApiDashboardsApi* | [**createDashboard**](docs/CrateApiDashboardsApi.md#createdashboard) | **POST** /api/v1/dashboards | 
*CrateApiDashboardsApi* | [**deleteDashboard**](docs/CrateApiDashboardsApi.md#deletedashboard) | **DELETE** /api/v1/dashboards/{dashboard_id} | 
*CrateApiDashboardsApi* | [**getDashboard**](docs/CrateApiDashboardsApi.md#getdashboard) | **GET** /api/v1/dashboards/{dashboard_id} | 
*CrateApiDashboardsApi* | [**getDashboardData**](docs/CrateApiDashboardsApi.md#getdashboarddata) | **GET** /api/v1/dashboards/{dashboard_id}/data | 
*CrateApiDashboardsApi* | [**getPublicDashboard**](docs/CrateApiDashboardsApi.md#getpublicdashboard) | **GET** /api/v1/public/dashboards/{share_token} | 
*CrateApiDashboardsApi* | [**listDashboards**](docs/CrateApiDashboardsApi.md#listdashboards) | **GET** /api/v1/dashboards | 
*CrateApiDashboardsApi* | [**updateDashboard**](docs/CrateApiDashboardsApi.md#updatedashboard) | **PATCH** /api/v1/dashboards/{dashboard_id} | 
*CrateApiDeploymentsApi* | [**correlateDeployments**](docs/CrateApiDeploymentsApi.md#correlatedeployments) | **GET** /api/v1/deployments/correlate/{incident_id} | 
*CrateApiDeploymentsApi* | [**createDeployment**](docs/CrateApiDeploymentsApi.md#createdeployment) | **POST** /api/v1/deployments | 
*CrateApiDeploymentsApi* | [**deleteDeployment**](docs/CrateApiDeploymentsApi.md#deletedeployment) | **DELETE** /api/v1/deployments/{deployment_id} | 
*CrateApiDeploymentsApi* | [**getDeployment**](docs/CrateApiDeploymentsApi.md#getdeployment) | **GET** /api/v1/deployments/{deployment_id} | 
*CrateApiDeploymentsApi* | [**listDeployments**](docs/CrateApiDeploymentsApi.md#listdeployments) | **GET** /api/v1/deployments | 
*CrateApiDeploymentsApi* | [**updateDeployment**](docs/CrateApiDeploymentsApi.md#updatedeployment) | **PATCH** /api/v1/deployments/{deployment_id} | 
*CrateApiEscalationPoliciesApi* | [**createEscalationPolicy**](docs/CrateApiEscalationPoliciesApi.md#createescalationpolicy) | **POST** /api/v1/escalation-policies | 
*CrateApiEscalationPoliciesApi* | [**deleteEscalationPolicy**](docs/CrateApiEscalationPoliciesApi.md#deleteescalationpolicy) | **DELETE** /api/v1/escalation-policies/{policy_id} | 
*CrateApiEscalationPoliciesApi* | [**getEscalationPolicy**](docs/CrateApiEscalationPoliciesApi.md#getescalationpolicy) | **GET** /api/v1/escalation-policies/{policy_id} | 
*CrateApiEscalationPoliciesApi* | [**listEscalationPolicies**](docs/CrateApiEscalationPoliciesApi.md#listescalationpolicies) | **GET** /api/v1/escalation-policies | 
*CrateApiEscalationPoliciesApi* | [**updateEscalationPolicy**](docs/CrateApiEscalationPoliciesApi.md#updateescalationpolicy) | **PATCH** /api/v1/escalation-policies/{policy_id} | 
*CrateApiExternalDependenciesApi* | [**createDependency**](docs/CrateApiExternalDependenciesApi.md#createdependency) | **POST** /api/v1/external-dependencies | 
*CrateApiExternalDependenciesApi* | [**deleteDependency**](docs/CrateApiExternalDependenciesApi.md#deletedependency) | **DELETE** /api/v1/external-dependencies/{dependency_id} | 
*CrateApiExternalDependenciesApi* | [**dependencySummary**](docs/CrateApiExternalDependenciesApi.md#dependencysummary) | **GET** /api/v1/external-dependencies/summary | 
*CrateApiExternalDependenciesApi* | [**getDependency**](docs/CrateApiExternalDependenciesApi.md#getdependency) | **GET** /api/v1/external-dependencies/{dependency_id} | 
*CrateApiExternalDependenciesApi* | [**listDependencies**](docs/CrateApiExternalDependenciesApi.md#listdependencies) | **GET** /api/v1/external-dependencies | 
*CrateApiExternalDependenciesApi* | [**listDependencyEvents**](docs/CrateApiExternalDependenciesApi.md#listdependencyevents) | **GET** /api/v1/external-dependencies/{dependency_id}/events | 
*CrateApiExternalDependenciesApi* | [**updateDependency**](docs/CrateApiExternalDependenciesApi.md#updatedependency) | **PATCH** /api/v1/external-dependencies/{dependency_id} | 
*CrateApiExternalDependenciesApi* | [**updateDependencyStatus**](docs/CrateApiExternalDependenciesApi.md#updatedependencystatus) | **POST** /api/v1/external-dependencies/{dependency_id}/status | 
*CrateApiHeartbeatsApi* | [**createHeartbeat**](docs/CrateApiHeartbeatsApi.md#createheartbeat) | **POST** /api/v1/heartbeats | Create a heartbeat. Session-authenticated callers get 410 before any body parsing or insert; API-key callers (Terraform) create normally. The copilot bypasses this gate via &#x60;insert_heartbeat_in_tx&#x60;.
*CrateApiHeartbeatsApi* | [**deleteHeartbeat**](docs/CrateApiHeartbeatsApi.md#deleteheartbeat) | **DELETE** /api/v1/heartbeats/{heartbeat_id} | Delete a heartbeat. The org-owned row resolves first (404), then session-authenticated callers get 410 — no transaction, delete, or audit row follows on the 410 path. API-key callers (Terraform) delete normally; the copilot bypasses via &#x60;delete_heartbeat_in_tx&#x60;.
*CrateApiHeartbeatsApi* | [**heartbeatPingGet**](docs/CrateApiHeartbeatsApi.md#heartbeatpingget) | **GET** /api/v1/ping/{token} | Public check-in. Unauthenticated: the token is the credential. Rate limiting runs in &#x60;app.rs&#x60; middleware (token bucket first, then IP bucket), before this handler ever sees the request. The route is registered as two method-specific handlers sharing &#x60;record_ping&#x60;, so the GET form never stores a payload.
*CrateApiHeartbeatsApi* | [**heartbeatPingPost**](docs/CrateApiHeartbeatsApi.md#heartbeatpingpost) | **POST** /api/v1/ping/{token} | 
*CrateApiHeartbeatsApi* | [**listHeartbeats**](docs/CrateApiHeartbeatsApi.md#listheartbeats) | **GET** /api/v1/heartbeats | 
*CrateApiHeartbeatsApi* | [**updateHeartbeat**](docs/CrateApiHeartbeatsApi.md#updateheartbeat) | **PATCH** /api/v1/heartbeats/{heartbeat_id} | Present-fields-only PATCH; explicit null for any field is a 422, mirroring &#x60;HeartbeatUpdateRequest&#x60;\&#39;s field validators. Update a heartbeat. The org-owned row resolves first (404), then session-authenticated callers get 410 — no body parsing, update, or audit row follows on the 410 path. API-key callers (Terraform) update normally; the copilot bypasses via &#x60;update_heartbeat_in_tx&#x60;.
*CrateApiInboundApi* | [**createInboundIntegration**](docs/CrateApiInboundApi.md#createinboundintegration) | **POST** /api/v1/inbound-integrations | 
*CrateApiInboundApi* | [**deleteInboundIntegration**](docs/CrateApiInboundApi.md#deleteinboundintegration) | **DELETE** /api/v1/inbound-integrations/{integration_id} | 
*CrateApiInboundApi* | [**getInboundIntegration**](docs/CrateApiInboundApi.md#getinboundintegration) | **GET** /api/v1/inbound-integrations/{integration_id} | 
*CrateApiInboundApi* | [**ingestAlert**](docs/CrateApiInboundApi.md#ingestalert) | **POST** /api/v1/ingest/{ingest_token} | 
*CrateApiInboundApi* | [**listInboundIntegrationEvents**](docs/CrateApiInboundApi.md#listinboundintegrationevents) | **GET** /api/v1/inbound-integrations/{integration_id}/events | 
*CrateApiInboundApi* | [**listInboundIntegrations**](docs/CrateApiInboundApi.md#listinboundintegrations) | **GET** /api/v1/inbound-integrations | 
*CrateApiInboundApi* | [**patchInboundIntegration**](docs/CrateApiInboundApi.md#patchinboundintegration) | **PATCH** /api/v1/inbound-integrations/{integration_id} | 
*CrateApiIncidentCommentsApi* | [**createIncidentComment**](docs/CrateApiIncidentCommentsApi.md#createincidentcomment) | **POST** /api/v1/incidents/{incident_id}/comments | 
*CrateApiIncidentCommentsApi* | [**deleteIncidentComment**](docs/CrateApiIncidentCommentsApi.md#deleteincidentcomment) | **DELETE** /api/v1/incidents/{incident_id}/comments/{comment_id} | 
*CrateApiIncidentCommentsApi* | [**listIncidentComments**](docs/CrateApiIncidentCommentsApi.md#listincidentcomments) | **GET** /api/v1/incidents/{incident_id}/comments | 
*CrateApiIncidentCommentsApi* | [**patchIncidentComment**](docs/CrateApiIncidentCommentsApi.md#patchincidentcomment) | **PATCH** /api/v1/incidents/{incident_id}/comments/{comment_id} | 
*CrateApiIncidentRecurrenceApi* | [**getIncidentCluster**](docs/CrateApiIncidentRecurrenceApi.md#getincidentcluster) | **GET** /api/v1/incident-clusters/{cluster_id} | 
*CrateApiIncidentRecurrenceApi* | [**listIncidentClusters**](docs/CrateApiIncidentRecurrenceApi.md#listincidentclusters) | **GET** /api/v1/incident-clusters | 
*CrateApiIncidentRecurrenceApi* | [**listSimilarIncidents**](docs/CrateApiIncidentRecurrenceApi.md#listsimilarincidents) | **GET** /api/v1/incidents/{incident_id}/similar | 
*CrateApiIncidentRolesApi* | [**assignIncidentRole**](docs/CrateApiIncidentRolesApi.md#assignincidentrole) | **POST** /api/v1/incidents/{incident_id}/roles | 
*CrateApiIncidentRolesApi* | [**listIncidentRoles**](docs/CrateApiIncidentRolesApi.md#listincidentroles) | **GET** /api/v1/incidents/{incident_id}/roles | 
*CrateApiIncidentRolesApi* | [**removeIncidentRole**](docs/CrateApiIncidentRolesApi.md#removeincidentrole) | **DELETE** /api/v1/incidents/{incident_id}/roles/{role_id} | 
*CrateApiIncidentTemplatesApi* | [**createIncidentTemplate**](docs/CrateApiIncidentTemplatesApi.md#createincidenttemplate) | **POST** /api/v1/incident-templates | 
*CrateApiIncidentTemplatesApi* | [**declareIncidentFromTemplate**](docs/CrateApiIncidentTemplatesApi.md#declareincidentfromtemplate) | **POST** /api/v1/incident-templates/{template_id}/declare | 
*CrateApiIncidentTemplatesApi* | [**deleteIncidentTemplate**](docs/CrateApiIncidentTemplatesApi.md#deleteincidenttemplate) | **DELETE** /api/v1/incident-templates/{template_id} | 
*CrateApiIncidentTemplatesApi* | [**getIncidentTemplate**](docs/CrateApiIncidentTemplatesApi.md#getincidenttemplate) | **GET** /api/v1/incident-templates/{template_id} | 
*CrateApiIncidentTemplatesApi* | [**listIncidentTemplates**](docs/CrateApiIncidentTemplatesApi.md#listincidenttemplates) | **GET** /api/v1/incident-templates | 
*CrateApiIncidentTemplatesApi* | [**updateIncidentTemplate**](docs/CrateApiIncidentTemplatesApi.md#updateincidenttemplate) | **PATCH** /api/v1/incident-templates/{template_id} | 
*CrateApiIncidentsApi* | [**acknowledgeIncident**](docs/CrateApiIncidentsApi.md#acknowledgeincident) | **POST** /api/v1/incidents/{incident_id}/acknowledge | 
*CrateApiIncidentsApi* | [**addIncidentUpdate**](docs/CrateApiIncidentsApi.md#addincidentupdate) | **POST** /api/v1/incidents/{incident_id}/updates | 
*CrateApiIncidentsApi* | [**createIncident**](docs/CrateApiIncidentsApi.md#createincident) | **POST** /api/v1/incidents | 
*CrateApiIncidentsApi* | [**getIncident**](docs/CrateApiIncidentsApi.md#getincident) | **GET** /api/v1/incidents/{incident_id} | 
*CrateApiIncidentsApi* | [**getIncidentMetrics**](docs/CrateApiIncidentsApi.md#getincidentmetrics) | **GET** /api/v1/incidents/metrics | 
*CrateApiIncidentsApi* | [**getPostmortem**](docs/CrateApiIncidentsApi.md#getpostmortem) | **GET** /api/v1/incidents/{incident_id}/postmortem | 
*CrateApiIncidentsApi* | [**getPostmortemMarkdown**](docs/CrateApiIncidentsApi.md#getpostmortemmarkdown) | **GET** /api/v1/incidents/{incident_id}/postmortem.md | 
*CrateApiIncidentsApi* | [**listIncidentUpdates**](docs/CrateApiIncidentsApi.md#listincidentupdates) | **GET** /api/v1/incidents/{incident_id}/updates | 
*CrateApiIncidentsApi* | [**listIncidents**](docs/CrateApiIncidentsApi.md#listincidents) | **GET** /api/v1/incidents | 
*CrateApiIncidentsApi* | [**patchIncident**](docs/CrateApiIncidentsApi.md#patchincident) | **PATCH** /api/v1/incidents/{incident_id} | 
*CrateApiIncidentsApi* | [**putPostmortem**](docs/CrateApiIncidentsApi.md#putpostmortem) | **PUT** /api/v1/incidents/{incident_id}/postmortem | 
*CrateApiMaintenanceApi* | [**createMaintenanceWindow**](docs/CrateApiMaintenanceApi.md#createmaintenancewindow) | **POST** /api/v1/maintenance-windows | Create a maintenance window. Session-authenticated callers get 410 before any body parsing or insert; API-key callers (Terraform) create normally. The copilot bypasses this gate via &#x60;insert_window_in_tx&#x60;.
*CrateApiMaintenanceApi* | [**deleteMaintenanceWindow**](docs/CrateApiMaintenanceApi.md#deletemaintenancewindow) | **DELETE** /api/v1/maintenance-windows/{window_id} | Delete a maintenance window. The org-owned row resolves first (404), then session-authenticated callers get 410 — no transaction, delete, or audit row follows on the 410 path. API-key callers (Terraform) delete normally; the copilot bypasses via &#x60;delete_window_in_tx&#x60;.
*CrateApiMaintenanceApi* | [**listMaintenanceNotices**](docs/CrateApiMaintenanceApi.md#listmaintenancenotices) | **GET** /api/v1/maintenance-windows/notices | 
*CrateApiMaintenanceApi* | [**listMaintenanceWindows**](docs/CrateApiMaintenanceApi.md#listmaintenancewindows) | **GET** /api/v1/maintenance-windows | 
*CrateApiMaintenanceApi* | [**maintenanceCalendar**](docs/CrateApiMaintenanceApi.md#maintenancecalendar) | **GET** /api/v1/maintenance-windows/calendar | 
*CrateApiMaintenanceApi* | [**patchMaintenanceWindow**](docs/CrateApiMaintenanceApi.md#patchmaintenancewindow) | **PATCH** /api/v1/maintenance-windows/{window_id} | Patch a maintenance window. The org-owned row resolves first (404), then session-authenticated callers get 410 — no body parsing, update, or audit row follows on the 410 path. API-key callers (Terraform) patch normally; the copilot bypasses via &#x60;patch_window_in_tx&#x60;.
*CrateApiMaintenanceApi* | [**previewMaintenanceOccurrences**](docs/CrateApiMaintenanceApi.md#previewmaintenanceoccurrences) | **GET** /api/v1/maintenance-windows/{window_id}/occurrences | 
*CrateApiMfaApi* | [**mfaConfirm**](docs/CrateApiMfaApi.md#mfaconfirm) | **POST** /api/v1/auth/mfa/confirm | 
*CrateApiMfaApi* | [**mfaDisable**](docs/CrateApiMfaApi.md#mfadisable) | **POST** /api/v1/auth/mfa/disable | 
*CrateApiMfaApi* | [**mfaEnroll**](docs/CrateApiMfaApi.md#mfaenroll) | **POST** /api/v1/auth/mfa/enroll | 
*CrateApiMfaApi* | [**mfaRegenerateBackupCodes**](docs/CrateApiMfaApi.md#mfaregeneratebackupcodes) | **POST** /api/v1/auth/mfa/backup-codes/regenerate | 
*CrateApiMfaApi* | [**mfaStatus**](docs/CrateApiMfaApi.md#mfastatus) | **GET** /api/v1/auth/mfa/status | 
*CrateApiMfaApi* | [**mfaVerify**](docs/CrateApiMfaApi.md#mfaverify) | **POST** /api/v1/auth/mfa/verify | 
*CrateApiMonitorDependenciesApi* | [**createMonitorDependency**](docs/CrateApiMonitorDependenciesApi.md#createmonitordependency) | **POST** /api/v1/monitors/{monitor_id}/dependencies | 
*CrateApiMonitorDependenciesApi* | [**deleteMonitorDependency**](docs/CrateApiMonitorDependenciesApi.md#deletemonitordependency) | **DELETE** /api/v1/monitors/{monitor_id}/dependencies | 
*CrateApiMonitorDependenciesApi* | [**listMonitorDependencies**](docs/CrateApiMonitorDependenciesApi.md#listmonitordependencies) | **GET** /api/v1/monitors/{monitor_id}/dependencies | 
*CrateApiMonitorDependenciesApi* | [**monitorDependencyGraph**](docs/CrateApiMonitorDependenciesApi.md#monitordependencygraph) | **GET** /api/v1/monitor-dependencies/graph | 
*CrateApiMonitorDependenciesApi* | [**monitorDependencySuggestions**](docs/CrateApiMonitorDependenciesApi.md#monitordependencysuggestions) | **GET** /api/v1/monitor-dependencies/suggestions | Read-only, computed dependency suggestions for the org. Emits only stated, inspectable signals — a shared service first, then a shared host — for ordered pairs that have no existing edge in either direction considered (an existing edge in the same direction suppresses the suggestion; the reverse direction stays suggestible and the copilot\&#39;s cycle check is the write-time guard). Deterministic order by &#x60;(monitor_id, depends_on_monitor_id)&#x60;, capped at 50. Never stored, never auto-applied, no audit, no cycle check.
*CrateApiMonitorGroupsApi* | [**createGroup**](docs/CrateApiMonitorGroupsApi.md#creategroup) | **POST** /api/v1/monitor-groups | 
*CrateApiMonitorGroupsApi* | [**deleteGroup**](docs/CrateApiMonitorGroupsApi.md#deletegroup) | **DELETE** /api/v1/monitor-groups/{group_id} | 
*CrateApiMonitorGroupsApi* | [**getGroup**](docs/CrateApiMonitorGroupsApi.md#getgroup) | **GET** /api/v1/monitor-groups/{group_id} | 
*CrateApiMonitorGroupsApi* | [**listGroups**](docs/CrateApiMonitorGroupsApi.md#listgroups) | **GET** /api/v1/monitor-groups | 
*CrateApiMonitorGroupsApi* | [**updateGroup**](docs/CrateApiMonitorGroupsApi.md#updategroup) | **PATCH** /api/v1/monitor-groups/{group_id} | 
*CrateApiMonitorRevisionsApi* | [**diffRevisions**](docs/CrateApiMonitorRevisionsApi.md#diffrevisions) | **GET** /api/v1/monitors/{monitor_id}/revisions/diff | 
*CrateApiMonitorRevisionsApi* | [**getRevision**](docs/CrateApiMonitorRevisionsApi.md#getrevision) | **GET** /api/v1/monitors/{monitor_id}/revisions/{revision_id} | 
*CrateApiMonitorRevisionsApi* | [**listRevisions**](docs/CrateApiMonitorRevisionsApi.md#listrevisions) | **GET** /api/v1/monitors/{monitor_id}/revisions | 
*CrateApiMonitorRevisionsApi* | [**restoreRevision**](docs/CrateApiMonitorRevisionsApi.md#restorerevision) | **POST** /api/v1/monitors/{monitor_id}/revisions/{revision_id}/restore | Restore one revision over its monitor, revalidating the snapshot against the effective row. Mirrors &#x60;restore_revision&#x60; in the Python router. Session callers get 410 (use the AI copilot); API-key callers restore normally.
*CrateApiMonitorsApi* | [**bulkMonitors**](docs/CrateApiMonitorsApi.md#bulkmonitors) | **POST** /api/v1/monitors/bulk | Bulk monitor actions. UI-only surface (the Terraform provider does not call it), so session-authenticated callers get 410 before any body parsing; API-key callers keep full access.
*CrateApiMonitorsApi* | [**checkNow**](docs/CrateApiMonitorsApi.md#checknow) | **POST** /api/v1/monitors/{monitor_id}/check-now | 
*CrateApiMonitorsApi* | [**createMonitor**](docs/CrateApiMonitorsApi.md#createmonitor) | **POST** /api/v1/monitors | Create a monitor. Session-authenticated callers get 410 before any body parsing or insert; API-key callers (Terraform) create normally.
*CrateApiMonitorsApi* | [**deleteMonitor**](docs/CrateApiMonitorsApi.md#deletemonitor) | **DELETE** /api/v1/monitors/{monitor_id} | 
*CrateApiMonitorsApi* | [**getMonitor**](docs/CrateApiMonitorsApi.md#getmonitor) | **GET** /api/v1/monitors/{monitor_id} | 
*CrateApiMonitorsApi* | [**listMonitors**](docs/CrateApiMonitorsApi.md#listmonitors) | **GET** /api/v1/monitors | 
*CrateApiMonitorsApi* | [**monitorHistory**](docs/CrateApiMonitorsApi.md#monitorhistory) | **GET** /api/v1/monitors/{monitor_id}/history | 
*CrateApiMonitorsApi* | [**monitorMetrics**](docs/CrateApiMonitorsApi.md#monitormetrics) | **GET** /api/v1/monitors/{monitor_id}/metrics | 
*CrateApiMonitorsApi* | [**monitorStats**](docs/CrateApiMonitorsApi.md#monitorstats) | **GET** /api/v1/monitors/{monitor_id}/stats | 
*CrateApiMonitorsApi* | [**updateMonitor**](docs/CrateApiMonitorsApi.md#updatemonitor) | **PATCH** /api/v1/monitors/{monitor_id} | 
*CrateApiOidcApi* | [**authorizeOidc**](docs/CrateApiOidcApi.md#authorizeoidc) | **GET** /api/v1/auth/oidc/{org_slug}/{provider_slug}/authorize | 
*CrateApiOidcApi* | [**createOidcProvider**](docs/CrateApiOidcApi.md#createoidcprovider) | **POST** /api/v1/oidc-providers | 
*CrateApiOidcApi* | [**deleteOidcProvider**](docs/CrateApiOidcApi.md#deleteoidcprovider) | **DELETE** /api/v1/oidc-providers/{provider_id} | 
*CrateApiOidcApi* | [**getOidcProvider**](docs/CrateApiOidcApi.md#getoidcprovider) | **GET** /api/v1/oidc-providers/{provider_id} | 
*CrateApiOidcApi* | [**linkOidcIdentity**](docs/CrateApiOidcApi.md#linkoidcidentity) | **POST** /api/v1/auth/oidc/link | 
*CrateApiOidcApi* | [**listMyOidcLinks**](docs/CrateApiOidcApi.md#listmyoidclinks) | **GET** /api/v1/auth/oidc/links | 
*CrateApiOidcApi* | [**listOidcProviders**](docs/CrateApiOidcApi.md#listoidcproviders) | **GET** /api/v1/oidc-providers | 
*CrateApiOidcApi* | [**listPublicOidcProviders**](docs/CrateApiOidcApi.md#listpublicoidcproviders) | **GET** /api/v1/auth/oidc/providers | 
*CrateApiOidcApi* | [**oidcCallback**](docs/CrateApiOidcApi.md#oidccallback) | **POST** /api/v1/auth/oidc/callback | 
*CrateApiOidcApi* | [**testOidcProvider**](docs/CrateApiOidcApi.md#testoidcprovider) | **POST** /api/v1/oidc-providers/{provider_id}/test | 
*CrateApiOidcApi* | [**unlinkOidcIdentity**](docs/CrateApiOidcApi.md#unlinkoidcidentity) | **DELETE** /api/v1/auth/oidc/link/{provider_id} | 
*CrateApiOidcApi* | [**updateOidcProvider**](docs/CrateApiOidcApi.md#updateoidcprovider) | **PATCH** /api/v1/oidc-providers/{provider_id} | 
*CrateApiOncallApi* | [**createOverride**](docs/CrateApiOncallApi.md#createoverride) | **POST** /api/v1/oncall-schedules/{schedule_id}/overrides | 
*CrateApiOncallApi* | [**createSchedule**](docs/CrateApiOncallApi.md#createschedule) | **POST** /api/v1/oncall-schedules | 
*CrateApiOncallApi* | [**deleteOverride**](docs/CrateApiOncallApi.md#deleteoverride) | **DELETE** /api/v1/oncall-schedules/{schedule_id}/overrides/{override_id} | 
*CrateApiOncallApi* | [**deleteSchedule**](docs/CrateApiOncallApi.md#deleteschedule) | **DELETE** /api/v1/oncall-schedules/{schedule_id} | 
*CrateApiOncallApi* | [**getCurrent**](docs/CrateApiOncallApi.md#getcurrent) | **GET** /api/v1/oncall-schedules/{schedule_id}/current | 
*CrateApiOncallApi* | [**listOverrides**](docs/CrateApiOncallApi.md#listoverrides) | **GET** /api/v1/oncall-schedules/{schedule_id}/overrides | 
*CrateApiOncallApi* | [**listSchedules**](docs/CrateApiOncallApi.md#listschedules) | **GET** /api/v1/oncall-schedules | 
*CrateApiOncallApi* | [**mintCalendarToken**](docs/CrateApiOncallApi.md#mintcalendartoken) | **POST** /api/v1/oncall/schedules/{schedule_id}/calendar-token | 
*CrateApiOncallApi* | [**publicOncallCalendar**](docs/CrateApiOncallApi.md#publiconcallcalendar) | **GET** /api/v1/oncall/calendar/{token} | 
*CrateApiOncallApi* | [**revokeCalendarToken**](docs/CrateApiOncallApi.md#revokecalendartoken) | **DELETE** /api/v1/oncall/schedules/{schedule_id}/calendar-token | 
*CrateApiOncallApi* | [**updateSchedule**](docs/CrateApiOncallApi.md#updateschedule) | **PATCH** /api/v1/oncall-schedules/{schedule_id} | 
*CrateApiOrgsApi* | [**createInvite**](docs/CrateApiOrgsApi.md#createinvite) | **POST** /api/v1/orgs/invites | 
*CrateApiOrgsApi* | [**getCurrentOrganization**](docs/CrateApiOrgsApi.md#getcurrentorganization) | **GET** /api/v1/orgs/current | 
*CrateApiOrgsApi* | [**listOrgMembers**](docs/CrateApiOrgsApi.md#listorgmembers) | **GET** /api/v1/orgs/members | 
*CrateApiOrgsApi* | [**removeOrgMember**](docs/CrateApiOrgsApi.md#removeorgmember) | **DELETE** /api/v1/orgs/members/{user_id} | 
*CrateApiOrgsApi* | [**updateCurrentOrganization**](docs/CrateApiOrgsApi.md#updatecurrentorganization) | **PATCH** /api/v1/orgs/current | 
*CrateApiProbeAgentsApi* | [**createProbeAgent**](docs/CrateApiProbeAgentsApi.md#createprobeagent) | **POST** /api/v1/probe-agents | 
*CrateApiProbeAgentsApi* | [**deleteProbeAgent**](docs/CrateApiProbeAgentsApi.md#deleteprobeagent) | **DELETE** /api/v1/probe-agents/{agent_id} | 
*CrateApiProbeAgentsApi* | [**enrollProbeAgent**](docs/CrateApiProbeAgentsApi.md#enrollprobeagent) | **POST** /api/v1/probe-agents/enroll | 
*CrateApiProbeAgentsApi* | [**listProbeAgentJobs**](docs/CrateApiProbeAgentsApi.md#listprobeagentjobs) | **GET** /api/v1/probe-agents/me/jobs | 
*CrateApiProbeAgentsApi* | [**listProbeAgents**](docs/CrateApiProbeAgentsApi.md#listprobeagents) | **GET** /api/v1/probe-agents | 
*CrateApiProbeAgentsApi* | [**postProbeAgentResult**](docs/CrateApiProbeAgentsApi.md#postprobeagentresult) | **POST** /api/v1/probe-agents/me/results | 
*CrateApiProbeAgentsApi* | [**probeAgentHeartbeat**](docs/CrateApiProbeAgentsApi.md#probeagentheartbeat) | **POST** /api/v1/probe-agents/me/heartbeat | 
*CrateApiProbeAgentsApi* | [**rotateProbeAgentSigningKey**](docs/CrateApiProbeAgentsApi.md#rotateprobeagentsigningkey) | **POST** /api/v1/probe-agents/{agent_id}/rotate-signing-key | 
*CrateApiProbeAgentsApi* | [**updateProbeAgent**](docs/CrateApiProbeAgentsApi.md#updateprobeagent) | **PATCH** /api/v1/probe-agents/{agent_id} | 
*CrateApiPushSubscriptionsApi* | [**createPushSubscription**](docs/CrateApiPushSubscriptionsApi.md#createpushsubscription) | **POST** /api/v1/push-subscriptions | 
*CrateApiPushSubscriptionsApi* | [**deletePushSubscription**](docs/CrateApiPushSubscriptionsApi.md#deletepushsubscription) | **DELETE** /api/v1/push-subscriptions/{subscription_id} | 
*CrateApiPushSubscriptionsApi* | [**listPushSubscriptions**](docs/CrateApiPushSubscriptionsApi.md#listpushsubscriptions) | **GET** /api/v1/push-subscriptions | 
*CrateApiPushSubscriptionsApi* | [**vapidPublicKey**](docs/CrateApiPushSubscriptionsApi.md#vapidpublickey) | **GET** /api/v1/push-subscriptions/vapid-public-key | 
*CrateApiRemediationApi* | [**createRemediationAction**](docs/CrateApiRemediationApi.md#createremediationaction) | **POST** /api/v1/remediation-actions | 
*CrateApiRemediationApi* | [**deleteRemediationAction**](docs/CrateApiRemediationApi.md#deleteremediationaction) | **DELETE** /api/v1/remediation-actions/{action_id} | 
*CrateApiRemediationApi* | [**getRemediationAction**](docs/CrateApiRemediationApi.md#getremediationaction) | **GET** /api/v1/remediation-actions/{action_id} | 
*CrateApiRemediationApi* | [**listRemediationActionRuns**](docs/CrateApiRemediationApi.md#listremediationactionruns) | **GET** /api/v1/remediation-actions/{action_id}/runs | 
*CrateApiRemediationApi* | [**listRemediationActions**](docs/CrateApiRemediationApi.md#listremediationactions) | **GET** /api/v1/remediation-actions | 
*CrateApiRemediationApi* | [**testRemediationAction**](docs/CrateApiRemediationApi.md#testremediationaction) | **POST** /api/v1/remediation-actions/{action_id}/test | 
*CrateApiRemediationApi* | [**updateRemediationAction**](docs/CrateApiRemediationApi.md#updateremediationaction) | **PATCH** /api/v1/remediation-actions/{action_id} | 
*CrateApiReportsApi* | [**exportSlaReport**](docs/CrateApiReportsApi.md#exportslareport) | **GET** /api/v1/reports/sla | 
*CrateApiRetentionApi* | [**getRetentionSettings**](docs/CrateApiRetentionApi.md#getretentionsettings) | **GET** /api/v1/retention/settings | 
*CrateApiRetentionApi* | [**patchRetentionSettings**](docs/CrateApiRetentionApi.md#patchretentionsettings) | **PATCH** /api/v1/retention/settings | 
*CrateApiRoutingRulesApi* | [**createRoutingRule**](docs/CrateApiRoutingRulesApi.md#createroutingrule) | **POST** /api/v1/routing-rules | 
*CrateApiRoutingRulesApi* | [**deleteRoutingRule**](docs/CrateApiRoutingRulesApi.md#deleteroutingrule) | **DELETE** /api/v1/routing-rules/{rule_id} | 
*CrateApiRoutingRulesApi* | [**getRoutingRule**](docs/CrateApiRoutingRulesApi.md#getroutingrule) | **GET** /api/v1/routing-rules/{rule_id} | 
*CrateApiRoutingRulesApi* | [**listRoutingRules**](docs/CrateApiRoutingRulesApi.md#listroutingrules) | **GET** /api/v1/routing-rules | 
*CrateApiRoutingRulesApi* | [**simulateRouting**](docs/CrateApiRoutingRulesApi.md#simulaterouting) | **POST** /api/v1/routing-rules/simulate | 
*CrateApiRoutingRulesApi* | [**updateRoutingRule**](docs/CrateApiRoutingRulesApi.md#updateroutingrule) | **PATCH** /api/v1/routing-rules/{rule_id} | 
*CrateApiRunbooksApi* | [**attachIncidentRunbook**](docs/CrateApiRunbooksApi.md#attachincidentrunbook) | **POST** /api/v1/incidents/{incident_id}/runbooks/{runbook_id}/attach | 
*CrateApiRunbooksApi* | [**createRunbook**](docs/CrateApiRunbooksApi.md#createrunbook) | **POST** /api/v1/runbooks | 
*CrateApiRunbooksApi* | [**deleteRunbook**](docs/CrateApiRunbooksApi.md#deleterunbook) | **DELETE** /api/v1/runbooks/{runbook_id} | 
*CrateApiRunbooksApi* | [**getRunbook**](docs/CrateApiRunbooksApi.md#getrunbook) | **GET** /api/v1/runbooks/{runbook_id} | 
*CrateApiRunbooksApi* | [**listIncidentRunbooks**](docs/CrateApiRunbooksApi.md#listincidentrunbooks) | **GET** /api/v1/incidents/{incident_id}/runbooks | 
*CrateApiRunbooksApi* | [**listRunbooks**](docs/CrateApiRunbooksApi.md#listrunbooks) | **GET** /api/v1/runbooks | 
*CrateApiRunbooksApi* | [**updateIncidentRunbookRun**](docs/CrateApiRunbooksApi.md#updateincidentrunbookrun) | **PATCH** /api/v1/incidents/{incident_id}/runbooks/{run_id} | 
*CrateApiRunbooksApi* | [**updateRunbook**](docs/CrateApiRunbooksApi.md#updaterunbook) | **PATCH** /api/v1/runbooks/{runbook_id} | 
*CrateApiScheduledReportsApi* | [**createScheduledReport**](docs/CrateApiScheduledReportsApi.md#createscheduledreport) | **POST** /api/v1/scheduled-reports | 
*CrateApiScheduledReportsApi* | [**deleteScheduledReport**](docs/CrateApiScheduledReportsApi.md#deletescheduledreport) | **DELETE** /api/v1/scheduled-reports/{report_id} | 
*CrateApiScheduledReportsApi* | [**getScheduledReport**](docs/CrateApiScheduledReportsApi.md#getscheduledreport) | **GET** /api/v1/scheduled-reports/{report_id} | 
*CrateApiScheduledReportsApi* | [**listReportRuns**](docs/CrateApiScheduledReportsApi.md#listreportruns) | **GET** /api/v1/scheduled-reports/{report_id}/runs | 
*CrateApiScheduledReportsApi* | [**listScheduledReports**](docs/CrateApiScheduledReportsApi.md#listscheduledreports) | **GET** /api/v1/scheduled-reports | 
*CrateApiScheduledReportsApi* | [**patchScheduledReport**](docs/CrateApiScheduledReportsApi.md#patchscheduledreport) | **PATCH** /api/v1/scheduled-reports/{report_id} | 
*CrateApiScheduledReportsApi* | [**runScheduledReport**](docs/CrateApiScheduledReportsApi.md#runscheduledreport) | **POST** /api/v1/scheduled-reports/{report_id}/run | 
*CrateApiScorecardsApi* | [**exportScorecardsCsv**](docs/CrateApiScorecardsApi.md#exportscorecardscsv) | **GET** /api/v1/scorecards/export.csv | 
*CrateApiScorecardsApi* | [**getScorecards**](docs/CrateApiScorecardsApi.md#getscorecards) | **GET** /api/v1/scorecards | 
*CrateApiSearchApi* | [**createSavedSearch**](docs/CrateApiSearchApi.md#createsavedsearch) | **POST** /api/v1/search/saved | 
*CrateApiSearchApi* | [**deleteSavedSearch**](docs/CrateApiSearchApi.md#deletesavedsearch) | **DELETE** /api/v1/search/saved/{saved_id} | 
*CrateApiSearchApi* | [**getSavedSearch**](docs/CrateApiSearchApi.md#getsavedsearch) | **GET** /api/v1/search/saved/{saved_id} | 
*CrateApiSearchApi* | [**globalSearch**](docs/CrateApiSearchApi.md#globalsearch) | **GET** /api/v1/search | 
*CrateApiSearchApi* | [**listSavedSearches**](docs/CrateApiSearchApi.md#listsavedsearches) | **GET** /api/v1/search/saved | 
*CrateApiSearchApi* | [**updateSavedSearch**](docs/CrateApiSearchApi.md#updatesavedsearch) | **PATCH** /api/v1/search/saved/{saved_id} | 
*CrateApiServicesApi* | [**createDependency2**](docs/CrateApiServicesApi.md#createdependency2) | **POST** /api/v1/services/{service_id}/dependencies | 
*CrateApiServicesApi* | [**createService**](docs/CrateApiServicesApi.md#createservice) | **POST** /api/v1/services | 
*CrateApiServicesApi* | [**deleteDependency2**](docs/CrateApiServicesApi.md#deletedependency2) | **DELETE** /api/v1/services/{service_id}/dependencies/{dep_id} | 
*CrateApiServicesApi* | [**deleteService**](docs/CrateApiServicesApi.md#deleteservice) | **DELETE** /api/v1/services/{service_id} | 
*CrateApiServicesApi* | [**getService**](docs/CrateApiServicesApi.md#getservice) | **GET** /api/v1/services/{service_id} | 
*CrateApiServicesApi* | [**getServiceGraph**](docs/CrateApiServicesApi.md#getservicegraph) | **GET** /api/v1/services/graph | 
*CrateApiServicesApi* | [**linkMonitor**](docs/CrateApiServicesApi.md#linkmonitor) | **POST** /api/v1/services/{service_id}/monitors/{monitor_id} | 
*CrateApiServicesApi* | [**listServices**](docs/CrateApiServicesApi.md#listservices) | **GET** /api/v1/services | 
*CrateApiServicesApi* | [**unlinkMonitor**](docs/CrateApiServicesApi.md#unlinkmonitor) | **DELETE** /api/v1/services/{service_id}/monitors/{monitor_id} | 
*CrateApiServicesApi* | [**updateService**](docs/CrateApiServicesApi.md#updateservice) | **PATCH** /api/v1/services/{service_id} | 
*CrateApiSilencesApi* | [**createSilence**](docs/CrateApiSilencesApi.md#createsilence) | **POST** /api/v1/silences | 
*CrateApiSilencesApi* | [**deleteSilence**](docs/CrateApiSilencesApi.md#deletesilence) | **DELETE** /api/v1/silences/{silence_id} | 
*CrateApiSilencesApi* | [**expireSilence**](docs/CrateApiSilencesApi.md#expiresilence) | **POST** /api/v1/silences/{silence_id}/expire | 
*CrateApiSilencesApi* | [**listActiveSilences**](docs/CrateApiSilencesApi.md#listactivesilences) | **GET** /api/v1/silences/active | 
*CrateApiSilencesApi* | [**listSilences**](docs/CrateApiSilencesApi.md#listsilences) | **GET** /api/v1/silences | 
*CrateApiSilencesApi* | [**updateSilence**](docs/CrateApiSilencesApi.md#updatesilence) | **PATCH** /api/v1/silences/{silence_id} | 
*CrateApiSlaPoliciesApi* | [**createSlaPolicy**](docs/CrateApiSlaPoliciesApi.md#createslapolicy) | **POST** /api/v1/sla-policies | 
*CrateApiSlaPoliciesApi* | [**deleteSlaPolicy**](docs/CrateApiSlaPoliciesApi.md#deleteslapolicy) | **DELETE** /api/v1/sla-policies/{policy_id} | 
*CrateApiSlaPoliciesApi* | [**getSlaPolicy**](docs/CrateApiSlaPoliciesApi.md#getslapolicy) | **GET** /api/v1/sla-policies/{policy_id} | 
*CrateApiSlaPoliciesApi* | [**listSlaPolicies**](docs/CrateApiSlaPoliciesApi.md#listslapolicies) | **GET** /api/v1/sla-policies | 
*CrateApiSlaPoliciesApi* | [**patchSlaPolicy**](docs/CrateApiSlaPoliciesApi.md#patchslapolicy) | **PATCH** /api/v1/sla-policies/{policy_id} | 
*CrateApiSlosApi* | [**createSlo**](docs/CrateApiSlosApi.md#createslo) | **POST** /api/v1/slos | 
*CrateApiSlosApi* | [**deleteSlo**](docs/CrateApiSlosApi.md#deleteslo) | **DELETE** /api/v1/slos/{slo_id} | 
*CrateApiSlosApi* | [**listSlos**](docs/CrateApiSlosApi.md#listslos) | **GET** /api/v1/slos | 
*CrateApiSlosApi* | [**updateSlo**](docs/CrateApiSlosApi.md#updateslo) | **PATCH** /api/v1/slos/{slo_id} | 
*CrateApiStatusApi* | [**confirmSubscription**](docs/CrateApiStatusApi.md#confirmsubscription) | **GET** /api/v1/status/{slug}/subscribe/confirm | 
*CrateApiStatusApi* | [**publicStatusCalendar**](docs/CrateApiStatusApi.md#publicstatuscalendar) | **GET** /api/v1/public/status/{slug}/calendar | 
*CrateApiStatusApi* | [**publicStatusHistory**](docs/CrateApiStatusApi.md#publicstatushistory) | **GET** /api/v1/public/status/{slug}/history | 
*CrateApiStatusApi* | [**publicStatusMaintenance**](docs/CrateApiStatusApi.md#publicstatusmaintenance) | **GET** /api/v1/public/status/{slug}/maintenance | 
*CrateApiStatusApi* | [**publicStatusMaintenanceIcs**](docs/CrateApiStatusApi.md#publicstatusmaintenanceics) | **GET** /api/v1/public/status/{slug}/maintenance.ics | 
*CrateApiStatusApi* | [**publicStatusPage**](docs/CrateApiStatusApi.md#publicstatuspage) | **GET** /api/v1/status/{slug} | 
*CrateApiStatusApi* | [**statusBadge**](docs/CrateApiStatusApi.md#statusbadge) | **GET** /api/v1/status/{slug}/badge.svg | 
*CrateApiStatusApi* | [**statusFeed**](docs/CrateApiStatusApi.md#statusfeed) | **GET** /api/v1/status/{slug}/feed.xml | 
*CrateApiStatusApi* | [**statusHistoryJson**](docs/CrateApiStatusApi.md#statushistoryjson) | **GET** /api/v1/status/{slug}/history.json | 
*CrateApiStatusApi* | [**statusSubscribe**](docs/CrateApiStatusApi.md#statussubscribe) | **POST** /api/v1/status/{slug}/subscribe | 
*CrateApiStatusApi* | [**statusUnsubscribe**](docs/CrateApiStatusApi.md#statusunsubscribe) | **GET** /api/v1/status/{slug}/unsubscribe | 
*CrateApiStatusSubscribersApi* | [**deleteSubscriber**](docs/CrateApiStatusSubscribersApi.md#deletesubscriber) | **DELETE** /api/v1/status-subscribers/{subscriber_id} | 
*CrateApiStatusSubscribersApi* | [**listNotifications**](docs/CrateApiStatusSubscribersApi.md#listnotifications) | **GET** /api/v1/status-subscribers/notifications | 
*CrateApiStatusSubscribersApi* | [**listSubscribers**](docs/CrateApiStatusSubscribersApi.md#listsubscribers) | **GET** /api/v1/status-subscribers | 
*CrateApiStatusSubscribersApi* | [**publicSubscribe**](docs/CrateApiStatusSubscribersApi.md#publicsubscribe) | **POST** /api/v1/public/status/{org_slug}/subscribe | 
*CrateApiStatusSubscribersApi* | [**publicUnsubscribe**](docs/CrateApiStatusSubscribersApi.md#publicunsubscribe) | **POST** /api/v1/public/status/{org_slug}/unsubscribe/{token} | 
*CrateApiUsageApi* | [**getAiUsageSummary**](docs/CrateApiUsageApi.md#getaiusagesummary) | **GET** /api/v1/usage/ai | 
*CrateApiUsageApi* | [**getUsageSummary**](docs/CrateApiUsageApi.md#getusagesummary) | **GET** /api/v1/usage/summary | 
*CrateApiUsageApi* | [**listAiRuns**](docs/CrateApiUsageApi.md#listairuns) | **GET** /api/v1/usage/ai/runs | 
*CrateApiUsageApi* | [**updateQuotas**](docs/CrateApiUsageApi.md#updatequotas) | **PATCH** /api/v1/usage/quotas | 
*CrateApiWebhooksApi* | [**createWebhook**](docs/CrateApiWebhooksApi.md#createwebhook) | **POST** /api/v1/webhooks | 
*CrateApiWebhooksApi* | [**deleteWebhook**](docs/CrateApiWebhooksApi.md#deletewebhook) | **DELETE** /api/v1/webhooks/{webhook_id} | 
*CrateApiWebhooksApi* | [**listWebhookDeliveries**](docs/CrateApiWebhooksApi.md#listwebhookdeliveries) | **GET** /api/v1/webhooks/{webhook_id}/deliveries | 
*CrateApiWebhooksApi* | [**listWebhooks**](docs/CrateApiWebhooksApi.md#listwebhooks) | **GET** /api/v1/webhooks | 
*CrateApiWebhooksApi* | [**retryWebhookDelivery**](docs/CrateApiWebhooksApi.md#retrywebhookdelivery) | **POST** /api/v1/webhooks/{webhook_id}/deliveries/{delivery_id}/replay | 
*CrateApiWebhooksApi* | [**revealWebhookSecret**](docs/CrateApiWebhooksApi.md#revealwebhooksecret) | **GET** /api/v1/webhooks/{webhook_id}/secret | 
*CrateApiWebhooksApi* | [**testWebhook**](docs/CrateApiWebhooksApi.md#testwebhook) | **POST** /api/v1/webhooks/{webhook_id}/test | 
*CrateApiWebhooksApi* | [**updateWebhook**](docs/CrateApiWebhooksApi.md#updatewebhook) | **PATCH** /api/v1/webhooks/{webhook_id} | 
*CrateApiWorkflowsApi* | [**createWorkflow**](docs/CrateApiWorkflowsApi.md#createworkflow) | **POST** /api/v1/workflows | 
*CrateApiWorkflowsApi* | [**deleteWorkflow**](docs/CrateApiWorkflowsApi.md#deleteworkflow) | **DELETE** /api/v1/workflows/{workflow_id} | 
*CrateApiWorkflowsApi* | [**getWorkflow**](docs/CrateApiWorkflowsApi.md#getworkflow) | **GET** /api/v1/workflows/{workflow_id} | 
*CrateApiWorkflowsApi* | [**listWorkflowRuns**](docs/CrateApiWorkflowsApi.md#listworkflowruns) | **GET** /api/v1/workflows/{workflow_id}/runs | 
*CrateApiWorkflowsApi* | [**listWorkflows**](docs/CrateApiWorkflowsApi.md#listworkflows) | **GET** /api/v1/workflows | 
*CrateApiWorkflowsApi* | [**runWorkflowNow**](docs/CrateApiWorkflowsApi.md#runworkflownow) | **POST** /api/v1/workflows/{workflow_id}/run-now | 
*CrateApiWorkflowsApi* | [**updateWorkflow**](docs/CrateApiWorkflowsApi.md#updateworkflow) | **PATCH** /api/v1/workflows/{workflow_id} | 
*OpsApi* | [**health**](docs/OpsApi.md#health) | **GET** /api/health | 
*OpsApi* | [**metrics**](docs/OpsApi.md#metrics) | **GET** /api/metrics | 
*OpsApi* | [**ready**](docs/OpsApi.md#ready) | **GET** /api/ready | 


### Models

- [AckLatencyStats](docs/AckLatencyStats.md)
- [ActionItem](docs/ActionItem.md)
- [AiByokStatus](docs/AiByokStatus.md)
- [AiClusterProposalRead](docs/AiClusterProposalRead.md)
- [AiConfigDiffRead](docs/AiConfigDiffRead.md)
- [AiExplanationRead](docs/AiExplanationRead.md)
- [AiRunRead](docs/AiRunRead.md)
- [AiSettingsRead](docs/AiSettingsRead.md)
- [AiUsageSummary](docs/AiUsageSummary.md)
- [AlertChannelRead](docs/AlertChannelRead.md)
- [AlertChannelTestResult](docs/AlertChannelTestResult.md)
- [AlertFatigueReport](docs/AlertFatigueReport.md)
- [AlertFatigueUserStats](docs/AlertFatigueUserStats.md)
- [ApiKeyCreated](docs/ApiKeyCreated.md)
- [ApiKeyRead](docs/ApiKeyRead.md)
- [AuditLogListResponse](docs/AuditLogListResponse.md)
- [AuditLogRead](docs/AuditLogRead.md)
- [BillingPlanRead](docs/BillingPlanRead.md)
- [BillingSubscriptionRead](docs/BillingSubscriptionRead.md)
- [BriefingRead](docs/BriefingRead.md)
- [BriefingRunRead](docs/BriefingRunRead.md)
- [CertificateDigestItem](docs/CertificateDigestItem.md)
- [CertificateDigestRead](docs/CertificateDigestRead.md)
- [CertificateRead](docs/CertificateRead.md)
- [ChaosDrillRow](docs/ChaosDrillRow.md)
- [ChaosDrillSummary](docs/ChaosDrillSummary.md)
- [CheckResultRead](docs/CheckResultRead.md)
- [CheckoutResponse](docs/CheckoutResponse.md)
- [Components](docs/Components.md)
- [ConfigSnapshotListResponse](docs/ConfigSnapshotListResponse.md)
- [ConfigSnapshotRead](docs/ConfigSnapshotRead.md)
- [CopilotExecuteResponse](docs/CopilotExecuteResponse.md)
- [CustomDashboardRead](docs/CustomDashboardRead.md)
- [DashboardDataResponse](docs/DashboardDataResponse.md)
- [DashboardStats](docs/DashboardStats.md)
- [DashboardWidgetRead](docs/DashboardWidgetRead.md)
- [DeadLetterItem](docs/DeadLetterItem.md)
- [DeliveryHealthReport](docs/DeliveryHealthReport.md)
- [DeliveryHealthTarget](docs/DeliveryHealthTarget.md)
- [DeliveryHealthTotals](docs/DeliveryHealthTotals.md)
- [DependencyEventRead](docs/DependencyEventRead.md)
- [DependencyRead](docs/DependencyRead.md)
- [DependencySummary](docs/DependencySummary.md)
- [DiffPreviewEntry](docs/DiffPreviewEntry.md)
- [DowntimeImpactReport](docs/DowntimeImpactReport.md)
- [EscalationPolicyRead](docs/EscalationPolicyRead.md)
- [EscalationPolicyRow](docs/EscalationPolicyRow.md)
- [EscalationStepRow](docs/EscalationStepRow.md)
- [GlobalSearchResponse](docs/GlobalSearchResponse.md)
- [HealthResponse](docs/HealthResponse.md)
- [HeartbeatPingResponse](docs/HeartbeatPingResponse.md)
- [HeartbeatRead](docs/HeartbeatRead.md)
- [ImpactSeverityBreakdown](docs/ImpactSeverityBreakdown.md)
- [InboundEventRead](docs/InboundEventRead.md)
- [InboundIntegrationRead](docs/InboundIntegrationRead.md)
- [IncidentCommentRead](docs/IncidentCommentRead.md)
- [IncidentRunbookRunRead](docs/IncidentRunbookRunRead.md)
- [IngestResponse](docs/IngestResponse.md)
- [InviteRead](docs/InviteRead.md)
- [LatencyMetrics](docs/LatencyMetrics.md)
- [LoginChallengeResponse](docs/LoginChallengeResponse.md)
- [LoginResponse](docs/LoginResponse.md)
- [MaintenanceCalendarEvent](docs/MaintenanceCalendarEvent.md)
- [MaintenanceNoticeRead](docs/MaintenanceNoticeRead.md)
- [MaintenanceOccurrencePreview](docs/MaintenanceOccurrencePreview.md)
- [MaintenanceWindowRead](docs/MaintenanceWindowRead.md)
- [MeResponse](docs/MeResponse.md)
- [MemberRead](docs/MemberRead.md)
- [MfaBackupCodesResponse](docs/MfaBackupCodesResponse.md)
- [MfaConfirmResponse](docs/MfaConfirmResponse.md)
- [MfaEnrollResponse](docs/MfaEnrollResponse.md)
- [MfaStatusResponse](docs/MfaStatusResponse.md)
- [MonitorBulkResult](docs/MonitorBulkResult.md)
- [MonitorDependencyGraph](docs/MonitorDependencyGraph.md)
- [MonitorDependencyGraphEdge](docs/MonitorDependencyGraphEdge.md)
- [MonitorDependencyGraphNode](docs/MonitorDependencyGraphNode.md)
- [MonitorDependencyList](docs/MonitorDependencyList.md)
- [MonitorDependencyRead](docs/MonitorDependencyRead.md)
- [MonitorDependencySuggestion](docs/MonitorDependencySuggestion.md)
- [MonitorGroupRead](docs/MonitorGroupRead.md)
- [MonitorMetrics](docs/MonitorMetrics.md)
- [MonitorRead](docs/MonitorRead.md)
- [MonitorRevisionRead](docs/MonitorRevisionRead.md)
- [MonitorStats](docs/MonitorStats.md)
- [NoisiestMonitorStats](docs/NoisiestMonitorStats.md)
- [NotificationDeliveryRead](docs/NotificationDeliveryRead.md)
- [OidcAuthenticatedResponse](docs/OidcAuthenticatedResponse.md)
- [OidcLinkRead](docs/OidcLinkRead.md)
- [OidcLinkRequiredResponse](docs/OidcLinkRequiredResponse.md)
- [OidcLinkResponse](docs/OidcLinkResponse.md)
- [OidcLoginChallengeResponse](docs/OidcLoginChallengeResponse.md)
- [OidcProviderCreateResponse](docs/OidcProviderCreateResponse.md)
- [OidcProviderListResponse](docs/OidcProviderListResponse.md)
- [OidcProviderRead](docs/OidcProviderRead.md)
- [OidcProviderTestResult](docs/OidcProviderTestResult.md)
- [OidcPublicProvider](docs/OidcPublicProvider.md)
- [OnCallParticipant](docs/OnCallParticipant.md)
- [OrgMembersResponse](docs/OrgMembersResponse.md)
- [OrgQuotaRead](docs/OrgQuotaRead.md)
- [OrgRead](docs/OrgRead.md)
- [PendingInviteRead](docs/PendingInviteRead.md)
- [PortalSessionResponse](docs/PortalSessionResponse.md)
- [ProbeAgentCreated](docs/ProbeAgentCreated.md)
- [ProbeAgentEnrolled](docs/ProbeAgentEnrolled.md)
- [ProbeAgentHeartbeatResponse](docs/ProbeAgentHeartbeatResponse.md)
- [ProbeAgentJobRead](docs/ProbeAgentJobRead.md)
- [ProbeAgentRead](docs/ProbeAgentRead.md)
- [ProbeAgentResultCreated](docs/ProbeAgentResultCreated.md)
- [ProbeAgentRotateResponse](docs/ProbeAgentRotateResponse.md)
- [ProbeAgentSignedCreated](docs/ProbeAgentSignedCreated.md)
- [PublicDashboardResponse](docs/PublicDashboardResponse.md)
- [PushSubscriptionRead](docs/PushSubscriptionRead.md)
- [ReadyResponse](docs/ReadyResponse.md)
- [RemediationActionRow](docs/RemediationActionRow.md)
- [RemediationRunRow](docs/RemediationRunRow.md)
- [ReportRunRead](docs/ReportRunRead.md)
- [RevisionDiffChange](docs/RevisionDiffChange.md)
- [RevisionDiffResponse](docs/RevisionDiffResponse.md)
- [RoutingRuleRead](docs/RoutingRuleRead.md)
- [RunbookRead](docs/RunbookRead.md)
- [RunbookStep](docs/RunbookStep.md)
- [SavedSearchRead](docs/SavedSearchRead.md)
- [ScheduleRead](docs/ScheduleRead.md)
- [ScheduledReportRead](docs/ScheduledReportRead.md)
- [SearchResultItem](docs/SearchResultItem.md)
- [SearchTypeResults](docs/SearchTypeResults.md)
- [ServiceCostProfileRead](docs/ServiceCostProfileRead.md)
- [ServiceDependencyRead](docs/ServiceDependencyRead.md)
- [ServiceGraphEdge](docs/ServiceGraphEdge.md)
- [ServiceGraphNode](docs/ServiceGraphNode.md)
- [ServiceGraphResponse](docs/ServiceGraphResponse.md)
- [ServiceHealth](docs/ServiceHealth.md)
- [ServiceMonitorRead](docs/ServiceMonitorRead.md)
- [ServiceRead](docs/ServiceRead.md)
- [SilenceRow](docs/SilenceRow.md)
- [SlaMonitorRow](docs/SlaMonitorRow.md)
- [SlaPolicyRow](docs/SlaPolicyRow.md)
- [SlaReport](docs/SlaReport.md)
- [SlaSummary](docs/SlaSummary.md)
- [SloRead](docs/SloRead.md)
- [StatusArchiveIncident](docs/StatusArchiveIncident.md)
- [StatusArchiveMonth](docs/StatusArchiveMonth.md)
- [StatusCalendarComponent](docs/StatusCalendarComponent.md)
- [StatusCalendarDay](docs/StatusCalendarDay.md)
- [StatusCalendarResponse](docs/StatusCalendarResponse.md)
- [StatusCheck](docs/StatusCheck.md)
- [StatusDailyBucket](docs/StatusDailyBucket.md)
- [StatusHistoryResponse](docs/StatusHistoryResponse.md)
- [StatusIncident](docs/StatusIncident.md)
- [StatusIncidentUpdate](docs/StatusIncidentUpdate.md)
- [StatusMonitor](docs/StatusMonitor.md)
- [StatusPageResponse](docs/StatusPageResponse.md)
- [StatusPostmortem](docs/StatusPostmortem.md)
- [StatusSubscriberRead](docs/StatusSubscriberRead.md)
- [StatusUpcomingMaintenance](docs/StatusUpcomingMaintenance.md)
- [StatusUpdateDraftRead](docs/StatusUpdateDraftRead.md)
- [SubscribeResponse](docs/SubscribeResponse.md)
- [SubscriberNotificationRead](docs/SubscriberNotificationRead.md)
- [SyntheticRunRow](docs/SyntheticRunRow.md)
- [TokenPair](docs/TokenPair.md)
- [UnsubscribeResponse](docs/UnsubscribeResponse.md)
- [UntrackedHttpsHost](docs/UntrackedHttpsHost.md)
- [UsageResource](docs/UsageResource.md)
- [UsageSummary](docs/UsageSummary.md)
- [UserOrgRead](docs/UserOrgRead.md)
- [UserRead](docs/UserRead.md)
- [VapidPublicKey](docs/VapidPublicKey.md)
- [WebhookDeliveryRead](docs/WebhookDeliveryRead.md)
- [WebhookRead](docs/WebhookRead.md)
- [WebhookSecret](docs/WebhookSecret.md)
- [WebhookTestResult](docs/WebhookTestResult.md)
- [WidgetData](docs/WidgetData.md)
- [WorkflowRow](docs/WorkflowRow.md)

### Authorization


Authentication schemes defined for the API:
<a id="ApiKeyHeader"></a>
#### ApiKeyHeader


- **Type**: API key
- **API key parameter name**: `X-API-Key`
- **Location**: HTTP header
<a id="bearer_auth"></a>
#### bearer_auth


- **Type**: HTTP Bearer Token authentication (JWT)

## About

This TypeScript SDK client supports the [Fetch API](https://fetch.spec.whatwg.org/)
and is automatically generated by the
[OpenAPI Generator](https://openapi-generator.tech) project:

- API version: `0.1.0`
- Package version: `0.1.0`
- Generator version: `7.28.0`
- Build package: `org.openapitools.codegen.languages.TypeScriptFetchClientCodegen`

The generated npm module supports the following:

- Environments
  * Node.js
  * Webpack
  * Browserify
- Language levels
  * ES5 - you must have a Promises/A+ library installed
  * ES6
- Module systems
  * CommonJS
  * ES6 module system


## Development

### Building

To build the TypeScript source code, you need to have Node.js and npm installed.
After cloning the repository, navigate to the project directory and run:

```bash
npm install
npm run build
```

### Publishing

Once you've built the package, you can publish it to npm:

```bash
npm publish
```

## License

[Proprietary]()
