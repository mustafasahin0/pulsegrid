# InboundEventRead


## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**external_id** | **str** |  | [optional] 
**id** | **int** |  | 
**incident_id** | **int** |  | [optional] 
**integration_id** | **int** |  | 
**org_id** | **int** |  | 
**payload_json** | **str** |  | 
**received_at** | **datetime** |  | 
**severity** | **str** |  | 
**title** | **str** |  | 

## Example

```python
from pulsegrid_sdk.models.inbound_event_read import InboundEventRead

# TODO update the JSON string below
json = "{}"
# create an instance of InboundEventRead from a JSON string
inbound_event_read_instance = InboundEventRead.from_json(json)
# print the JSON string representation of the object
print(InboundEventRead.to_json())

# convert the object into a dict
inbound_event_read_dict = inbound_event_read_instance.to_dict()
# create an instance of InboundEventRead from a dict
inbound_event_read_from_dict = InboundEventRead.from_dict(inbound_event_read_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


