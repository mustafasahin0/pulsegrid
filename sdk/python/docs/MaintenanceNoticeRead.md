# MaintenanceNoticeRead

One planned maintenance notice (:func:`GET /maintenance-windows/notices`).

## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**created_at** | **datetime** |  | 
**error_message** | **str** |  | 
**id** | **int** |  | 
**kind** | **str** |  | 
**org_id** | **int** |  | 
**scheduled_for** | **datetime** |  | 
**sent_at** | **datetime** |  | 
**status** | **str** |  | 
**window_id** | **int** |  | 

## Example

```python
from pulsegrid_sdk.models.maintenance_notice_read import MaintenanceNoticeRead

# TODO update the JSON string below
json = "{}"
# create an instance of MaintenanceNoticeRead from a JSON string
maintenance_notice_read_instance = MaintenanceNoticeRead.from_json(json)
# print the JSON string representation of the object
print(MaintenanceNoticeRead.to_json())

# convert the object into a dict
maintenance_notice_read_dict = maintenance_notice_read_instance.to_dict()
# create an instance of MaintenanceNoticeRead from a dict
maintenance_notice_read_from_dict = MaintenanceNoticeRead.from_dict(maintenance_notice_read_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


