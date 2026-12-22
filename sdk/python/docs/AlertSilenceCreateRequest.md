# AlertSilenceCreateRequest


## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**ends_at** | **datetime** |  | 
**match_severity** | **str** |  | [optional] 
**monitor_id** | **int** |  | [optional] 
**name** | **str** |  | 
**reason** | **str** |  | [optional] 
**starts_at** | **datetime** |  | 

## Example

```python
from pulsegrid_sdk.models.alert_silence_create_request import AlertSilenceCreateRequest

# TODO update the JSON string below
json = "{}"
# create an instance of AlertSilenceCreateRequest from a JSON string
alert_silence_create_request_instance = AlertSilenceCreateRequest.from_json(json)
# print the JSON string representation of the object
print(AlertSilenceCreateRequest.to_json())

# convert the object into a dict
alert_silence_create_request_dict = alert_silence_create_request_instance.to_dict()
# create an instance of AlertSilenceCreateRequest from a dict
alert_silence_create_request_from_dict = AlertSilenceCreateRequest.from_dict(alert_silence_create_request_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


