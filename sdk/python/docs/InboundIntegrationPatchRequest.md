# InboundIntegrationPatchRequest

Partial update — only the provided fields change.  All columns are NOT NULL, so an explicit ``null`` for any of them is rejected (toggling means sending ``false``/``true``).

## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**auto_create_incident** | **bool** |  | [optional] 
**default_severity** | **str** |  | [optional] 
**is_active** | **bool** |  | [optional] 
**name** | **str** |  | [optional] 
**source_type** | **str** |  | [optional] 

## Example

```python
from pulsegrid_sdk.models.inbound_integration_patch_request import InboundIntegrationPatchRequest

# TODO update the JSON string below
json = "{}"
# create an instance of InboundIntegrationPatchRequest from a JSON string
inbound_integration_patch_request_instance = InboundIntegrationPatchRequest.from_json(json)
# print the JSON string representation of the object
print(InboundIntegrationPatchRequest.to_json())

# convert the object into a dict
inbound_integration_patch_request_dict = inbound_integration_patch_request_instance.to_dict()
# create an instance of InboundIntegrationPatchRequest from a dict
inbound_integration_patch_request_from_dict = InboundIntegrationPatchRequest.from_dict(inbound_integration_patch_request_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


