# RoutingRulePatchRequest

Partial update — only the provided fields change.  The NOT NULL columns reject an explicit ``null``; the two match filters are nullable, so an explicit ``null`` there *clears* the filter (the rule then matches any severity / any tag set).

## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**is_active** | **bool** |  | [optional] 
**match_severity** | **str** |  | [optional] 
**match_tag** | **str** |  | [optional] 
**name** | **str** |  | [optional] 
**priority** | **int** |  | [optional] 
**target_channel** | **str** |  | [optional] 
**target_config** | **Dict[str, object]** |  | [optional] 

## Example

```python
from pulsegrid_sdk.models.routing_rule_patch_request import RoutingRulePatchRequest

# TODO update the JSON string below
json = "{}"
# create an instance of RoutingRulePatchRequest from a JSON string
routing_rule_patch_request_instance = RoutingRulePatchRequest.from_json(json)
# print the JSON string representation of the object
print(RoutingRulePatchRequest.to_json())

# convert the object into a dict
routing_rule_patch_request_dict = routing_rule_patch_request_instance.to_dict()
# create an instance of RoutingRulePatchRequest from a dict
routing_rule_patch_request_from_dict = RoutingRulePatchRequest.from_dict(routing_rule_patch_request_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


