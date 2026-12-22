# InboundIntegrationCreateRequest


## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**auto_create_incident** | **bool** |  | [optional] [default to True]
**default_severity** | **str** |  | [optional] [default to 'warning']
**name** | **str** |  | 
**source_type** | **str** |  | [optional] [default to 'generic']

## Example

```python
from pulsegrid_sdk.models.inbound_integration_create_request import InboundIntegrationCreateRequest

# TODO update the JSON string below
json = "{}"
# create an instance of InboundIntegrationCreateRequest from a JSON string
inbound_integration_create_request_instance = InboundIntegrationCreateRequest.from_json(json)
# print the JSON string representation of the object
print(InboundIntegrationCreateRequest.to_json())

# convert the object into a dict
inbound_integration_create_request_dict = inbound_integration_create_request_instance.to_dict()
# create an instance of InboundIntegrationCreateRequest from a dict
inbound_integration_create_request_from_dict = InboundIntegrationCreateRequest.from_dict(inbound_integration_create_request_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


