# AlertChannelRead


## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**active_hours** | **List[Dict[str, object]]** |  | [optional] 
**config** | **Dict[str, object]** |  | 
**created_at** | **datetime** |  | 
**id** | **int** |  | 
**is_active** | **bool** |  | 
**org_id** | **int** |  | 
**type** | **str** |  | 

## Example

```python
from pulsegrid_sdk.models.alert_channel_read import AlertChannelRead

# TODO update the JSON string below
json = "{}"
# create an instance of AlertChannelRead from a JSON string
alert_channel_read_instance = AlertChannelRead.from_json(json)
# print the JSON string representation of the object
print(AlertChannelRead.to_json())

# convert the object into a dict
alert_channel_read_dict = alert_channel_read_instance.to_dict()
# create an instance of AlertChannelRead from a dict
alert_channel_read_from_dict = AlertChannelRead.from_dict(alert_channel_read_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


