# RoutingRuleRead


## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**created_at** | **datetime** |  | 
**id** | **int** |  | 
**is_active** | **bool** |  | 
**match_severity** | **str** |  | [optional] 
**match_tag** | **str** |  | [optional] 
**name** | **str** |  | 
**org_id** | **int** |  | 
**priority** | **int** |  | 
**target_channel** | **str** |  | 
**target_config** | **object** |  | 

## Example

```python
from pulsegrid_sdk.models.routing_rule_read import RoutingRuleRead

# TODO update the JSON string below
json = "{}"
# create an instance of RoutingRuleRead from a JSON string
routing_rule_read_instance = RoutingRuleRead.from_json(json)
# print the JSON string representation of the object
print(RoutingRuleRead.to_json())

# convert the object into a dict
routing_rule_read_dict = routing_rule_read_instance.to_dict()
# create an instance of RoutingRuleRead from a dict
routing_rule_read_from_dict = RoutingRuleRead.from_dict(routing_rule_read_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


