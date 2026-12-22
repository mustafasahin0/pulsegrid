# MaintenanceWindowPatchRequest

``PATCH /maintenance-windows/{id}`` body — only present fields change.  Template rows only: patching a materialized occurrence (``parent_id`` set) is rejected by the endpoint with 400 — edit the series, not an occurrence. Explicit nulls clear ``recurrence_days`` / ``recurrence_until``; the merged state is validated by the endpoint (weekly needs weekdays, ``recurrence_until`` after ``starts_at``, no recurrence fields on ``none``, duration <= 30 days).

## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**ends_at** | **datetime** |  | [optional] 
**is_public** | **bool** |  | [optional] 
**monitor_id** | **int** |  | [optional] 
**notify_subscribers** | **bool** |  | [optional] 
**recurrence** | **str** |  | [optional] 
**recurrence_days** | **str** |  | [optional] 
**recurrence_interval** | **int** |  | [optional] 
**recurrence_until** | **datetime** |  | [optional] 
**starts_at** | **datetime** |  | [optional] 
**title** | **str** |  | [optional] 

## Example

```python
from pulsegrid_sdk.models.maintenance_window_patch_request import MaintenanceWindowPatchRequest

# TODO update the JSON string below
json = "{}"
# create an instance of MaintenanceWindowPatchRequest from a JSON string
maintenance_window_patch_request_instance = MaintenanceWindowPatchRequest.from_json(json)
# print the JSON string representation of the object
print(MaintenanceWindowPatchRequest.to_json())

# convert the object into a dict
maintenance_window_patch_request_dict = maintenance_window_patch_request_instance.to_dict()
# create an instance of MaintenanceWindowPatchRequest from a dict
maintenance_window_patch_request_from_dict = MaintenanceWindowPatchRequest.from_dict(maintenance_window_patch_request_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


