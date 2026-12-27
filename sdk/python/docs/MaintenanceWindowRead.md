# MaintenanceWindowRead


## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**created_at** | **datetime** |  | 
**created_by** | **int** |  | [optional] 
**ends_at** | **datetime** |  | 
**id** | **int** |  | 
**is_public** | **bool** |  | 
**monitor_id** | **int** |  | [optional] 
**next_occurrence_at** | **datetime** |  | [optional] 
**notify_subscribers** | **bool** |  | 
**org_id** | **int** |  | 
**parent_id** | **int** |  | [optional] 
**recurrence** | **str** |  | 
**recurrence_days** | **str** |  | [optional] 
**recurrence_interval** | **int** |  | 
**recurrence_until** | **datetime** |  | [optional] 
**starts_at** | **datetime** |  | 
**title** | **str** |  | 

## Example

```python
from pulsegrid_sdk.models.maintenance_window_read import MaintenanceWindowRead

# TODO update the JSON string below
json = "{}"
# create an instance of MaintenanceWindowRead from a JSON string
maintenance_window_read_instance = MaintenanceWindowRead.from_json(json)
# print the JSON string representation of the object
print(MaintenanceWindowRead.to_json())

# convert the object into a dict
maintenance_window_read_dict = maintenance_window_read_instance.to_dict()
# create an instance of MaintenanceWindowRead from a dict
maintenance_window_read_from_dict = MaintenanceWindowRead.from_dict(maintenance_window_read_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


