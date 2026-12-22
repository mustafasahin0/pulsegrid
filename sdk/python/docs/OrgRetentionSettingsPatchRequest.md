# OrgRetentionSettingsPatchRequest

Partial update of the org's retention windows.  Every field is optional; an omitted field is left untouched. An *explicit* ``null`` resets the field to inherit the global default (the columns are nullable by design — the deliberate contrast with ``OrgQuotaPatchRequest``, whose NOT NULL columns reject nulls). Bounds mirror ``app.core.retention.WINDOWS`` and the ``RETENTION_*_DAYS`` config validation. ``extra=\"forbid\"`` rejects unknown fields with 422.

## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**agent_investigations_days** | **int** |  | [optional] 
**anomaly_events_days** | **int** |  | [optional] 
**audit_logs_days** | **int** |  | [optional] 
**check_results_days** | **int** |  | [optional] 
**external_dependency_events_days** | **int** |  | [optional] 
**inbound_events_days** | **int** |  | [optional] 
**monitor_revisions_days** | **int** |  | [optional] 
**notification_deliveries_days** | **int** |  | [optional] 
**remediation_runs_days** | **int** |  | [optional] 
**report_runs_days** | **int** |  | [optional] 
**subscriber_notifications_days** | **int** |  | [optional] 
**synthetic_runs_days** | **int** |  | [optional] 
**webhook_deliveries_days** | **int** |  | [optional] 

## Example

```python
from pulsegrid_sdk.models.org_retention_settings_patch_request import OrgRetentionSettingsPatchRequest

# TODO update the JSON string below
json = "{}"
# create an instance of OrgRetentionSettingsPatchRequest from a JSON string
org_retention_settings_patch_request_instance = OrgRetentionSettingsPatchRequest.from_json(json)
# print the JSON string representation of the object
print(OrgRetentionSettingsPatchRequest.to_json())

# convert the object into a dict
org_retention_settings_patch_request_dict = org_retention_settings_patch_request_instance.to_dict()
# create an instance of OrgRetentionSettingsPatchRequest from a dict
org_retention_settings_patch_request_from_dict = OrgRetentionSettingsPatchRequest.from_dict(org_retention_settings_patch_request_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


