# OnCallOverrideCreateRequest


## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**ends_at** | **datetime** |  | 
**reason** | **str** |  | [optional] 
**responder_email** | **str** |  | 
**responder_name** | **str** |  | 
**starts_at** | **datetime** |  | 

## Example

```python
from pulsegrid_sdk.models.on_call_override_create_request import OnCallOverrideCreateRequest

# TODO update the JSON string below
json = "{}"
# create an instance of OnCallOverrideCreateRequest from a JSON string
on_call_override_create_request_instance = OnCallOverrideCreateRequest.from_json(json)
# print the JSON string representation of the object
print(OnCallOverrideCreateRequest.to_json())

# convert the object into a dict
on_call_override_create_request_dict = on_call_override_create_request_instance.to_dict()
# create an instance of OnCallOverrideCreateRequest from a dict
on_call_override_create_request_from_dict = OnCallOverrideCreateRequest.from_dict(on_call_override_create_request_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


