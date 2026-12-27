# DashboardWidgetRead


## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**group_id** | **int** |  | [optional] 
**monitor_id** | **int** |  | [optional] 
**title** | **str** |  | [optional] 
**type** | **str** |  | 

## Example

```python
from pulsegrid_sdk.models.dashboard_widget_read import DashboardWidgetRead

# TODO update the JSON string below
json = "{}"
# create an instance of DashboardWidgetRead from a JSON string
dashboard_widget_read_instance = DashboardWidgetRead.from_json(json)
# print the JSON string representation of the object
print(DashboardWidgetRead.to_json())

# convert the object into a dict
dashboard_widget_read_dict = dashboard_widget_read_instance.to_dict()
# create an instance of DashboardWidgetRead from a dict
dashboard_widget_read_from_dict = DashboardWidgetRead.from_dict(dashboard_widget_read_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


