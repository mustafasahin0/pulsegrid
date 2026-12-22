# RouteSimulateRequest

A candidate alert payload to match against the org's active rules.  ``severity`` is optional (a rule with a ``match_severity`` filter only matches when it equals this), and ``tags`` defaults to an empty list. Neither is required — an empty payload matches exactly the rules whose filters are all unset.

## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**severity** | **str** |  | [optional] 
**tags** | **List[str]** |  | [optional] 

## Example

```python
from pulsegrid_sdk.models.route_simulate_request import RouteSimulateRequest

# TODO update the JSON string below
json = "{}"
# create an instance of RouteSimulateRequest from a JSON string
route_simulate_request_instance = RouteSimulateRequest.from_json(json)
# print the JSON string representation of the object
print(RouteSimulateRequest.to_json())

# convert the object into a dict
route_simulate_request_dict = route_simulate_request_instance.to_dict()
# create an instance of RouteSimulateRequest from a dict
route_simulate_request_from_dict = RouteSimulateRequest.from_dict(route_simulate_request_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


