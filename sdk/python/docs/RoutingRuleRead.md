# RoutingRuleRead

A rule as returned by the API.  ``target_config`` comes from the model's parsing property, so invalid stored JSON degrades to ``{}`` instead of breaking a listing.

## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**created_at** | **datetime** |  | 
**id** | **int** |  | 
**is_active** | **bool** |  | 
**match_severity** | **str** |  | 
**match_tag** | **str** |  | 
**name** | **str** |  | 
**org_id** | **int** |  | 
**priority** | **int** |  | 
**target_channel** | **str** |  | 
**target_config** | **Dict[str, object]** |  | 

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


