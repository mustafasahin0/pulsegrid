# StatusPageResponse


## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**announcement_banner** | **str** |  | [optional] 
**brand_color** | **str** |  | [optional] 
**generated_at** | **datetime** |  | 
**logo_url** | **str** |  | [optional] 
**monitors** | [**List[StatusMonitor]**](StatusMonitor.md) |  | 
**open_incidents** | [**List[StatusIncident]**](StatusIncident.md) |  | 
**org_name** | **str** |  | 
**org_slug** | **str** |  | 
**postmortems** | [**List[StatusPostmortem]**](StatusPostmortem.md) |  | [optional] [default to []]
**recent_checks** | [**List[StatusCheck]**](StatusCheck.md) |  | 
**recently_resolved_incidents** | [**List[StatusIncident]**](StatusIncident.md) |  | [optional] [default to []]
**truncated** | **bool** |  | [optional] [default to False]
**upcoming_maintenance** | [**List[StatusUpcomingMaintenance]**](StatusUpcomingMaintenance.md) |  | [optional] [default to []]

## Example

```python
from pulsegrid_sdk.models.status_page_response import StatusPageResponse

# TODO update the JSON string below
json = "{}"
# create an instance of StatusPageResponse from a JSON string
status_page_response_instance = StatusPageResponse.from_json(json)
# print the JSON string representation of the object
print(StatusPageResponse.to_json())

# convert the object into a dict
status_page_response_dict = status_page_response_instance.to_dict()
# create an instance of StatusPageResponse from a dict
status_page_response_from_dict = StatusPageResponse.from_dict(status_page_response_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


