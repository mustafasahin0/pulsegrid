# MaintenanceWindowCreateRequest


## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**ends_at** | **datetime** |  | 
**is_public** | **bool** |  | [optional] [default to True]
**monitor_id** | **int** |  | [optional] 
**notify_subscribers** | **bool** |  | [optional] [default to False]
**recurrence** | **str** |  | [optional] [default to 'none']
**recurrence_days** | **str** |  | [optional] 
**recurrence_interval** | **int** |  | [optional] [default to 1]
**recurrence_until** | **datetime** |  | [optional] 
**starts_at** | **datetime** |  | 
**title** | **str** |  | 

## Example

```python
from pulsegrid_sdk.models.maintenance_window_create_request import MaintenanceWindowCreateRequest

# TODO update the JSON string below
json = "{}"
# create an instance of MaintenanceWindowCreateRequest from a JSON string
maintenance_window_create_request_instance = MaintenanceWindowCreateRequest.from_json(json)
# print the JSON string representation of the object
print(MaintenanceWindowCreateRequest.to_json())

# convert the object into a dict
maintenance_window_create_request_dict = maintenance_window_create_request_instance.to_dict()
# create an instance of MaintenanceWindowCreateRequest from a dict
maintenance_window_create_request_from_dict = MaintenanceWindowCreateRequest.from_dict(maintenance_window_create_request_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


