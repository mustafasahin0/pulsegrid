# InboundIntegrationRead


## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**auto_create_incident** | **bool** |  | 
**created_at** | **datetime** |  | 
**default_severity** | **str** |  | 
**events_received** | **int** |  | 
**id** | **int** |  | 
**ingest_token** | **str** |  | 
**is_active** | **bool** |  | 
**name** | **str** |  | 
**org_id** | **int** |  | 
**source_type** | **str** |  | 

## Example

```python
from pulsegrid_sdk.models.inbound_integration_read import InboundIntegrationRead

# TODO update the JSON string below
json = "{}"
# create an instance of InboundIntegrationRead from a JSON string
inbound_integration_read_instance = InboundIntegrationRead.from_json(json)
# print the JSON string representation of the object
print(InboundIntegrationRead.to_json())

# convert the object into a dict
inbound_integration_read_dict = inbound_integration_read_instance.to_dict()
# create an instance of InboundIntegrationRead from a dict
inbound_integration_read_from_dict = InboundIntegrationRead.from_dict(inbound_integration_read_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


