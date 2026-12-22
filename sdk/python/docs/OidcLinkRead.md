# OidcLinkRead


## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**display_name** | **str** |  | 
**issuer** | **str** |  | 
**linked_at** | **datetime** |  | 
**provider_id** | **int** |  | 
**provider_slug** | **str** |  | 

## Example

```python
from pulsegrid_sdk.models.oidc_link_read import OidcLinkRead

# TODO update the JSON string below
json = "{}"
# create an instance of OidcLinkRead from a JSON string
oidc_link_read_instance = OidcLinkRead.from_json(json)
# print the JSON string representation of the object
print(OidcLinkRead.to_json())

# convert the object into a dict
oidc_link_read_dict = oidc_link_read_instance.to_dict()
# create an instance of OidcLinkRead from a dict
oidc_link_read_from_dict = OidcLinkRead.from_dict(oidc_link_read_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


