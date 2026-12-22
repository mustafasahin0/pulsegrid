# DashboardWidget

One widget spec stored in ``custom_dashboards.widgets_json``.  ``monitor_id`` / ``group_id`` narrow a widget to a single monitor or group (validated against the org at write time); NULL means the widget covers the whole org. ``title`` overrides the type's default heading.

## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**group_id** | **int** |  | [optional] 
**monitor_id** | **int** |  | [optional] 
**title** | **str** |  | [optional] 
**type** | **str** |  | 

## Example

```python
from pulsegrid_sdk.models.dashboard_widget import DashboardWidget

# TODO update the JSON string below
json = "{}"
# create an instance of DashboardWidget from a JSON string
dashboard_widget_instance = DashboardWidget.from_json(json)
# print the JSON string representation of the object
print(DashboardWidget.to_json())

# convert the object into a dict
dashboard_widget_dict = dashboard_widget_instance.to_dict()
# create an instance of DashboardWidget from a dict
dashboard_widget_from_dict = DashboardWidget.from_dict(dashboard_widget_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


