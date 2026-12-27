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
*CrateApiApiKeysApi* | [**createApiKey**](docs/CrateApiApiKeysApi.md#createapikey) | **POST** /api/v1/api-keys | 
*CrateApiApiKeysApi* | [**deleteApiKey**](docs/CrateApiApiKeysApi.md#deleteapikey) | **DELETE** /api/v1/api-keys/{key_id} | 
*CrateApiApiKeysApi* | [**listApiKeys**](docs/CrateApiApiKeysApi.md#listapikeys) | **GET** /api/v1/api-keys | 
*CrateApiAuditApi* | [**listAuditLogs**](docs/CrateApiAuditApi.md#listauditlogs) | **GET** /api/v1/audit-logs | 
*CrateApiAuthApi* | [**acceptInvite**](docs/CrateApiAuthApi.md#acceptinvite) | **POST** /api/v1/auth/accept-invite | 
*CrateApiAuthApi* | [**login**](docs/CrateApiAuthApi.md#login) | **POST** /api/v1/auth/login | 
*CrateApiAuthApi* | [**refresh**](docs/CrateApiAuthApi.md#refresh) | **POST** /api/v1/auth/refresh | 
*CrateApiAuthApi* | [**register**](docs/CrateApiAuthApi.md#register) | **POST** /api/v1/auth/register | 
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
*CrateApiInboundApi* | [**createInboundIntegration**](docs/CrateApiInboundApi.md#createinboundintegration) | **POST** /api/v1/inbound-integrations | 
*CrateApiInboundApi* | [**deleteInboundIntegration**](docs/CrateApiInboundApi.md#deleteinboundintegration) | **DELETE** /api/v1/inbound-integrations/{integration_id} | 
*CrateApiInboundApi* | [**getInboundIntegration**](docs/CrateApiInboundApi.md#getinboundintegration) | **GET** /api/v1/inbound-integrations/{integration_id} | 
*CrateApiInboundApi* | [**ingestAlert**](docs/CrateApiInboundApi.md#ingestalert) | **POST** /api/v1/ingest/{ingest_token} | 
*CrateApiInboundApi* | [**listInboundIntegrationEvents**](docs/CrateApiInboundApi.md#listinboundintegrationevents) | **GET** /api/v1/inbound-integrations/{integration_id}/events | 
*CrateApiInboundApi* | [**listInboundIntegrations**](docs/CrateApiInboundApi.md#listinboundintegrations) | **GET** /api/v1/inbound-integrations | 
*CrateApiInboundApi* | [**patchInboundIntegration**](docs/CrateApiInboundApi.md#patchinboundintegration) | **PATCH** /api/v1/inbound-integrations/{integration_id} | 
*CrateApiMaintenanceApi* | [**createMaintenanceWindow**](docs/CrateApiMaintenanceApi.md#createmaintenancewindow) | **POST** /api/v1/maintenance-windows | 
*CrateApiMaintenanceApi* | [**deleteMaintenanceWindow**](docs/CrateApiMaintenanceApi.md#deletemaintenancewindow) | **DELETE** /api/v1/maintenance-windows/{window_id} | 
*CrateApiMaintenanceApi* | [**listMaintenanceNotices**](docs/CrateApiMaintenanceApi.md#listmaintenancenotices) | **GET** /api/v1/maintenance-windows/notices | 
*CrateApiMaintenanceApi* | [**listMaintenanceWindows**](docs/CrateApiMaintenanceApi.md#listmaintenancewindows) | **GET** /api/v1/maintenance-windows | 
*CrateApiMaintenanceApi* | [**maintenanceCalendar**](docs/CrateApiMaintenanceApi.md#maintenancecalendar) | **GET** /api/v1/maintenance-windows/calendar | 
*CrateApiMaintenanceApi* | [**patchMaintenanceWindow**](docs/CrateApiMaintenanceApi.md#patchmaintenancewindow) | **PATCH** /api/v1/maintenance-windows/{window_id} | 
*CrateApiMaintenanceApi* | [**previewMaintenanceOccurrences**](docs/CrateApiMaintenanceApi.md#previewmaintenanceoccurrences) | **GET** /api/v1/maintenance-windows/{window_id}/occurrences | 
*CrateApiMfaApi* | [**mfaConfirm**](docs/CrateApiMfaApi.md#mfaconfirm) | **POST** /api/v1/auth/mfa/confirm | 
*CrateApiMfaApi* | [**mfaDisable**](docs/CrateApiMfaApi.md#mfadisable) | **POST** /api/v1/auth/mfa/disable | 
*CrateApiMfaApi* | [**mfaEnroll**](docs/CrateApiMfaApi.md#mfaenroll) | **POST** /api/v1/auth/mfa/enroll | 
*CrateApiMfaApi* | [**mfaRegenerateBackupCodes**](docs/CrateApiMfaApi.md#mfaregeneratebackupcodes) | **POST** /api/v1/auth/mfa/backup-codes/regenerate | 
*CrateApiMfaApi* | [**mfaStatus**](docs/CrateApiMfaApi.md#mfastatus) | **GET** /api/v1/auth/mfa/status | 
*CrateApiMfaApi* | [**mfaVerify**](docs/CrateApiMfaApi.md#mfaverify) | **POST** /api/v1/auth/mfa/verify | 
*CrateApiMonitorRevisionsApi* | [**restoreRevision**](docs/CrateApiMonitorRevisionsApi.md#restorerevision) | **POST** /api/v1/monitors/{monitor_id}/revisions/{revision_id}/restore | Restore one revision over its monitor, revalidating the snapshot against the effective row. Mirrors &#x60;restore_revision&#x60; in the Python router.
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
*CrateApiOrgsApi* | [**createInvite**](docs/CrateApiOrgsApi.md#createinvite) | **POST** /api/v1/orgs/invites | 
*CrateApiOrgsApi* | [**getCurrentOrganization**](docs/CrateApiOrgsApi.md#getcurrentorganization) | **GET** /api/v1/orgs/current | 
*CrateApiOrgsApi* | [**listOrgMembers**](docs/CrateApiOrgsApi.md#listorgmembers) | **GET** /api/v1/orgs/members | 
*CrateApiOrgsApi* | [**removeOrgMember**](docs/CrateApiOrgsApi.md#removeorgmember) | **DELETE** /api/v1/orgs/members/{user_id} | 
*CrateApiOrgsApi* | [**updateCurrentOrganization**](docs/CrateApiOrgsApi.md#updatecurrentorganization) | **PATCH** /api/v1/orgs/current | 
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
*CrateApiScheduledReportsApi* | [**createScheduledReport**](docs/CrateApiScheduledReportsApi.md#createscheduledreport) | **POST** /api/v1/scheduled-reports | 
*CrateApiScheduledReportsApi* | [**deleteScheduledReport**](docs/CrateApiScheduledReportsApi.md#deletescheduledreport) | **DELETE** /api/v1/scheduled-reports/{report_id} | 
*CrateApiScheduledReportsApi* | [**getScheduledReport**](docs/CrateApiScheduledReportsApi.md#getscheduledreport) | **GET** /api/v1/scheduled-reports/{report_id} | 
*CrateApiScheduledReportsApi* | [**listReportRuns**](docs/CrateApiScheduledReportsApi.md#listreportruns) | **GET** /api/v1/scheduled-reports/{report_id}/runs | 
*CrateApiScheduledReportsApi* | [**listScheduledReports**](docs/CrateApiScheduledReportsApi.md#listscheduledreports) | **GET** /api/v1/scheduled-reports | 
*CrateApiScheduledReportsApi* | [**patchScheduledReport**](docs/CrateApiScheduledReportsApi.md#patchscheduledreport) | **PATCH** /api/v1/scheduled-reports/{report_id} | 
*CrateApiScheduledReportsApi* | [**runScheduledReport**](docs/CrateApiScheduledReportsApi.md#runscheduledreport) | **POST** /api/v1/scheduled-reports/{report_id}/run | 
*CrateApiSearchApi* | [**createSavedSearch**](docs/CrateApiSearchApi.md#createsavedsearch) | **POST** /api/v1/search/saved | 
*CrateApiSearchApi* | [**deleteSavedSearch**](docs/CrateApiSearchApi.md#deletesavedsearch) | **DELETE** /api/v1/search/saved/{saved_id} | 
*CrateApiSearchApi* | [**getSavedSearch**](docs/CrateApiSearchApi.md#getsavedsearch) | **GET** /api/v1/search/saved/{saved_id} | 
*CrateApiSearchApi* | [**globalSearch**](docs/CrateApiSearchApi.md#globalsearch) | **GET** /api/v1/search | 
*CrateApiSearchApi* | [**listSavedSearches**](docs/CrateApiSearchApi.md#listsavedsearches) | **GET** /api/v1/search/saved | 
*CrateApiSearchApi* | [**updateSavedSearch**](docs/CrateApiSearchApi.md#updatesavedsearch) | **PATCH** /api/v1/search/saved/{saved_id} | 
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
*CrateApiUsageApi* | [**getUsageSummary**](docs/CrateApiUsageApi.md#getusagesummary) | **GET** /api/v1/usage/summary | 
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
- [CertificateRead](docs/CertificateRead.md)
- [ChaosDrillRow](docs/ChaosDrillRow.md)
- [ChaosDrillSummary](docs/ChaosDrillSummary.md)
- [CheckResultRead](docs/CheckResultRead.md)
- [CheckoutResponse](docs/CheckoutResponse.md)
- [Components](docs/Components.md)
- [ConfigSnapshotListResponse](docs/ConfigSnapshotListResponse.md)
- [ConfigSnapshotRead](docs/ConfigSnapshotRead.md)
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
- [DowntimeImpactReport](docs/DowntimeImpactReport.md)
- [GlobalSearchResponse](docs/GlobalSearchResponse.md)
- [HealthResponse](docs/HealthResponse.md)
- [HeartbeatPingResponse](docs/HeartbeatPingResponse.md)
- [HeartbeatRead](docs/HeartbeatRead.md)
- [ImpactSeverityBreakdown](docs/ImpactSeverityBreakdown.md)
- [InboundEventRead](docs/InboundEventRead.md)
- [InboundIntegrationRead](docs/InboundIntegrationRead.md)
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
- [RunbookRead](docs/RunbookRead.md)
- [RunbookStep](docs/RunbookStep.md)
- [SavedSearchRead](docs/SavedSearchRead.md)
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
- [SlaMonitorRow](docs/SlaMonitorRow.md)
- [SlaReport](docs/SlaReport.md)
- [SlaSummary](docs/SlaSummary.md)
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
- [SubscribeResponse](docs/SubscribeResponse.md)
- [SubscriberNotificationRead](docs/SubscriberNotificationRead.md)
- [SyntheticRunRow](docs/SyntheticRunRow.md)
- [TokenPair](docs/TokenPair.md)
- [UnsubscribeResponse](docs/UnsubscribeResponse.md)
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
