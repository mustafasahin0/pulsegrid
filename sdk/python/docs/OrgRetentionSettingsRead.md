# OrgRetentionSettingsRead

Stored retention windows plus resolved effective values.  Stored ``*_days`` are NULL when inheriting; ``effective_*_days`` is the stored value or the global default, computed by the handler via ``app.core.retention.resolve_effective_days`` (never ORM-mapped).

## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**agent_investigations_days** | **int** |  | 
**anomaly_events_days** | **int** |  | 
**audit_logs_days** | **int** |  | 
**check_results_days** | **int** |  | 
**effective_agent_investigations_days** | **int** |  | 
**effective_anomaly_events_days** | **int** |  | 
**effective_audit_logs_days** | **int** |  | 
**effective_check_results_days** | **int** |  | 
**effective_external_dependency_events_days** | **int** |  | 
**effective_inbound_events_days** | **int** |  | 
**effective_monitor_revisions_days** | **int** |  | 
**effective_notification_deliveries_days** | **int** |  | 
**effective_remediation_runs_days** | **int** |  | 
**effective_report_runs_days** | **int** |  | 
**effective_subscriber_notifications_days** | **int** |  | 
**effective_synthetic_runs_days** | **int** |  | 
**effective_webhook_deliveries_days** | **int** |  | 
**external_dependency_events_days** | **int** |  | 
**id** | **int** |  | 
**inbound_events_days** | **int** |  | 
**last_purged_at** | **datetime** |  | 
**monitor_revisions_days** | **int** |  | 
**notification_deliveries_days** | **int** |  | 
**org_id** | **int** |  | 
**remediation_runs_days** | **int** |  | 
**report_runs_days** | **int** |  | 
**subscriber_notifications_days** | **int** |  | 
**synthetic_runs_days** | **int** |  | 
**updated_at** | **datetime** |  | 
**webhook_deliveries_days** | **int** |  | 

## Example

```python
from pulsegrid_sdk.models.org_retention_settings_read import OrgRetentionSettingsRead

# TODO update the JSON string below
json = "{}"
# create an instance of OrgRetentionSettingsRead from a JSON string
org_retention_settings_read_instance = OrgRetentionSettingsRead.from_json(json)
# print the JSON string representation of the object
print(OrgRetentionSettingsRead.to_json())

# convert the object into a dict
org_retention_settings_read_dict = org_retention_settings_read_instance.to_dict()
# create an instance of OrgRetentionSettingsRead from a dict
org_retention_settings_read_from_dict = OrgRetentionSettingsRead.from_dict(org_retention_settings_read_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


