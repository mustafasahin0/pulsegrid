# RoutingRuleCreateRequest

Register a routing rule.  ``target_config`` is the channel-specific config object (``{\"emails\": [...]}`` for email, ``{\"webhook_url\": ...}`` for a hook). The two match filters narrow the rule: a filter left NULL matches anything, so a rule with neither set is the catch-all.

## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**is_active** | **bool** |  | [optional] [default to True]
**match_severity** | **str** |  | [optional] 
**match_tag** | **str** |  | [optional] 
**name** | **str** |  | 
**priority** | **int** |  | [optional] [default to 100]
**target_channel** | **str** |  | [optional] [default to 'email']
**target_config** | **Dict[str, object]** |  | [optional] 

## Example

```python
from pulsegrid_sdk.models.routing_rule_create_request import RoutingRuleCreateRequest

# TODO update the JSON string below
json = "{}"
# create an instance of RoutingRuleCreateRequest from a JSON string
routing_rule_create_request_instance = RoutingRuleCreateRequest.from_json(json)
# print the JSON string representation of the object
print(RoutingRuleCreateRequest.to_json())

# convert the object into a dict
routing_rule_create_request_dict = routing_rule_create_request_instance.to_dict()
# create an instance of RoutingRuleCreateRequest from a dict
routing_rule_create_request_from_dict = RoutingRuleCreateRequest.from_dict(routing_rule_create_request_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


