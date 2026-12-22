# WidgetData

One computed widget: its resolved title plus live aggregated data.

## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**data** | **Dict[str, object]** |  | 
**title** | **str** |  | 
**type** | **str** |  | 

## Example

```python
from pulsegrid_sdk.models.widget_data import WidgetData

# TODO update the JSON string below
json = "{}"
# create an instance of WidgetData from a JSON string
widget_data_instance = WidgetData.from_json(json)
# print the JSON string representation of the object
print(WidgetData.to_json())

# convert the object into a dict
widget_data_dict = widget_data_instance.to_dict()
# create an instance of WidgetData from a dict
widget_data_from_dict = WidgetData.from_dict(widget_data_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


