# SubscribeResponse


## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**message** | **str** |  | 
**status** | **str** |  | 

## Example

```python
from pulsegrid_sdk.models.subscribe_response import SubscribeResponse

# TODO update the JSON string below
json = "{}"
# create an instance of SubscribeResponse from a JSON string
subscribe_response_instance = SubscribeResponse.from_json(json)
# print the JSON string representation of the object
print(SubscribeResponse.to_json())

# convert the object into a dict
subscribe_response_dict = subscribe_response_instance.to_dict()
# create an instance of SubscribeResponse from a dict
subscribe_response_from_dict = SubscribeResponse.from_dict(subscribe_response_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


