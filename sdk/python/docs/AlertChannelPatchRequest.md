# AlertChannelPatchRequest


## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**active_hours** | **List[Dict[str, object]]** |  | [optional] 
**config** | **Dict[str, object]** |  | [optional] 
**is_active** | **bool** |  | [optional] 

## Example

```python
from pulsegrid_sdk.models.alert_channel_patch_request import AlertChannelPatchRequest

# TODO update the JSON string below
json = "{}"
# create an instance of AlertChannelPatchRequest from a JSON string
alert_channel_patch_request_instance = AlertChannelPatchRequest.from_json(json)
# print the JSON string representation of the object
print(AlertChannelPatchRequest.to_json())

# convert the object into a dict
alert_channel_patch_request_dict = alert_channel_patch_request_instance.to_dict()
# create an instance of AlertChannelPatchRequest from a dict
alert_channel_patch_request_from_dict = AlertChannelPatchRequest.from_dict(alert_channel_patch_request_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


