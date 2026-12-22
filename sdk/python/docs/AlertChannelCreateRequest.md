# AlertChannelCreateRequest


## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**active_hours** | **List[Dict[str, object]]** |  | [optional] 
**config** | **Dict[str, object]** |  | 
**type** | **str** |  | 

## Example

```python
from pulsegrid_sdk.models.alert_channel_create_request import AlertChannelCreateRequest

# TODO update the JSON string below
json = "{}"
# create an instance of AlertChannelCreateRequest from a JSON string
alert_channel_create_request_instance = AlertChannelCreateRequest.from_json(json)
# print the JSON string representation of the object
print(AlertChannelCreateRequest.to_json())

# convert the object into a dict
alert_channel_create_request_dict = alert_channel_create_request_instance.to_dict()
# create an instance of AlertChannelCreateRequest from a dict
alert_channel_create_request_from_dict = AlertChannelCreateRequest.from_dict(alert_channel_create_request_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


